"""Confere a consistência entre predições, métricas e arquivos da entrega."""

import argparse
import csv
import json

import numpy as np
import torch

from dados import RAIZ, RESULTADOS, baixar, carregar_particoes, hash_imagem, ler_pacientes
from treinar import metricas_teste


def exigir(condicao, mensagem):
    if not condicao:
        raise ValueError(mensagem)


def verificar_metricas(rotulos, scores, registro, nome):
    limiar = registro["limiar"]
    exigir(np.isfinite(scores).all() and ((0 <= scores) & (scores <= 1)).all()
           and 0 <= limiar <= 1, f"Escore ou limiar inválido em {nome}.")
    calculadas = metricas_teste(rotulos, scores, limiar, [])
    exigir(calculadas["matriz_confusao"] == registro["matriz_confusao"],
           f"Matriz divergente em {nome}.")
    for chave in ("acuracia", "acuracia_balanceada", "average_precision", "roc_auc"):
        exigir(np.isclose(calculadas[chave], registro[chave]), f"{chave} divergente em {nome}.")
    for classe in ("0", "1", "macro avg", "weighted avg"):
        for metrica in ("precision", "recall", "f1-score", "support"):
            exigir(np.isclose(calculadas["relatorio"][classe][metrica],
                              registro["relatorio"][classe][metrica]),
                   f"{metrica} de {classe} divergente em {nome}.")


def verificar_particoes(indices, amostras):
    datasets = carregar_particoes(baixar())
    pacientes = ler_pacientes(datasets)
    grupos, hashes = set(), set()
    for split, ds in datasets.items():
        selecionados = {pacientes[split][i] for i in ds.indices}
        imagens = {hash_imagem(imagem) for imagem in ds.imagens}
        exigir(not (grupos & selecionados), f"Paciente presente em mais de uma partição: {split}.")
        exigir(len(imagens) == len(ds) and not (hashes & imagens), f"Imagens duplicadas: {split}.")
        grupos.update(selecionados)
        hashes.update(imagens)
    teste = datasets["test"]
    exigir(not ({hash_imagem(img) for img in teste.imagens} & teste.hashes_teste_anterior),
           "Imagem da avaliação inicial presente no teste final.")
    exigir(indices == dict(zip(teste.indices, teste.rotulos)), "CSV divergente da partição de teste.")
    por_indice = {indice: i for i, indice in enumerate(teste.indices)}
    for indice, imagem in zip(amostras["indices"], amostras["imagens"]):
        exigir(np.array_equal(imagem, teste.imagens[por_indice[indice]]),
               f"Imagem da demonstração divergente da fonte: {indice}.")
    print("Partições auditadas por paciente, imagem e origem das amostras.")


def verificar_comparacao(indices):
    comparacao = json.loads((RESULTADOS / "comparacao_cnn.json").read_text())
    with (RESULTADOS / "predicoes_comparacao_cnn.csv").open(newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    usados = {int(linha["indice_oficial"]): int(linha["rotulo"]) for linha in linhas}
    teste = comparacao["auditoria"]["particoes"]["test"]
    exigir(len(usados) == len(linhas) == teste["exames"], "Tamanho da comparação divergente.")
    exigir(usados == indices, "A comparação deve usar os mesmos exames da avaliação principal.")
    exigir(sum(usados.values()) == teste["positivos"], "Rótulos da comparação divergentes.")
    exigir(comparacao["escolha_validacao"] == max(comparacao["ap_validacao"],
                                                  key=comparacao["ap_validacao"].get),
           "Escolha da CNN divergente da validação.")
    rotulos = np.array([int(linha["rotulo"]) for linha in linhas])
    for nome, metrica in comparacao["teste"].items():
        scores = np.array([float(linha[nome]) for linha in linhas], dtype=np.float32)
        verificar_metricas(rotulos, scores, metrica, nome)
    pesos = torch.load(RESULTADOS / "cnn_ampliada.pt", map_location="cpu", weights_only=True)
    exigir(pesos["limiar"] == comparacao["teste"]["candidata"]["limiar"],
           "Limiar divergente na CNN ampliada.")


def executar(auditar_dados=False):
    resumo = json.loads((RESULTADOS / "metricas.json").read_text())
    with (RESULTADOS / "predicoes_teste.csv").open(newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    rotulos = np.array([int(linha["rotulo"]) for linha in linhas])
    indices = {int(linha["indice_oficial"]): int(linha["rotulo"]) for linha in linhas}
    teste = resumo["contagens"]["test"]
    exigir(len(linhas) == len(indices) == teste["usadas"], "Índices de teste repetidos ou ausentes.")
    exigir(rotulos.sum() == teste["positivas"], "Total de positivos inconsistente.")

    for chave in ("modelos", "referencia_cb3cc82"):
        for nome, metrica in resumo[chave].items():
            coluna = nome if chave == "modelos" else f"{nome} (anterior)"
            scores = np.array([float(linha[coluna]) for linha in linhas], dtype=np.float32)
            verificar_metricas(rotulos, scores, metrica, coluna)
            pasta = RESULTADOS if chave == "modelos" else RESULTADOS / "referencia"
            pesos = torch.load(pasta / f"{nome}.pt", map_location="cpu", weights_only=True)
            exigir(pesos["limiar"] == metrica["limiar"], f"Limiar divergente em {coluna}.")

    verificar_comparacao(indices)

    with np.load(RESULTADOS / "amostras_demo.npz", allow_pickle=False) as amostras:
        exigir(amostras["imagens"].shape == (6, 64, 64), "Amostras do protótipo inválidas.")
        exigir(all(indices.get(int(i)) == int(y) for i, y in zip(amostras["indices"], amostras["rotulos"])),
               "Amostra do protótipo fora do teste.")
        if auditar_dados:
            verificar_particoes(indices, amostras)

    notebooks = list((RAIZ / "notebooks").glob("*.ipynb"))
    exigir(len(notebooks) == 3, "A Fase 4 deve conter três notebooks.")
    for arquivo in notebooks:
        notebook = json.loads(arquivo.read_text())
        for celula in notebook["cells"]:
            if celula["cell_type"] == "code":
                exigir(celula["execution_count"] is not None, f"Célula não executada em {arquivo.name}.")
                exigir(not any(o["output_type"] == "error" for o in celula["outputs"]),
                       f"Erro registrado em {arquivo.name}.")
    for nome in ("metricas.png", "matrizes_confusao.png", "curva_precisao_recall.png", "comparacao_cnn.png"):
        exigir((RESULTADOS / nome).read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),
               f"Evidência inválida: {nome}.")
    exigir((RAIZ / "output/pdf/relatorio_preprocessamento.pdf").read_bytes().startswith(b"%PDF"),
           "Relatório PDF inválido.")
    print("Fase 4: predições, métricas, pesos, amostras, notebooks e evidências consistentes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dados", action="store_true", help="Confere as partições na fonte pública.")
    executar(parser.parse_args().dados)
