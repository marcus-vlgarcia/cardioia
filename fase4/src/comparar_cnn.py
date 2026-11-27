"""Compara uma CNN com mais negativos, auditando pacientes pelo índice oficial."""

import csv
import json

import numpy as np
import torch
from sklearn.metrics import average_precision_score

from dados import (COLUNA_CARDIOMEGALIA, RESULTADOS, SEMENTE, baixar,
                   carregar_particoes, hash_imagem, ler_pacientes)
from modelos import carregar_prototipo, cnn_simples
from treinar import ajustar, avaliar_escores, criar_loaders, metricas_teste

EPOCAS_CANDIDATA = 18
NEGATIVOS_POR_POSITIVO = 8


def preparar_comparacao(arquivo):
    datasets = carregar_particoes(arquivo)
    pacientes = ler_pacientes(datasets)
    treino, validacao, teste = (datasets[nome] for nome in ("train", "val", "test"))
    grupos = {s: {pacientes[s][i] for i in ds.indices} for s, ds in datasets.items()}
    # Mantém os exemplos originais e acrescenta negativos sem repetir paciente
    # de validação/teste ou imagem das partições usadas para avaliar.
    vistos = treino.hashes_teste_anterior | teste.hashes_teste_anterior
    for ds in (treino, validacao, teste):
        vistos.update(hash_imagem(imagem) for imagem in ds.imagens)
    bloqueados = grupos["val"] | grupos["test"]
    with np.load(arquivo, allow_pickle=False) as fonte:
        imagens = fonte["train_images"]
        rotulos = fonte["train_labels"][:, COLUNA_CARDIOMEGALIA]
    rng = np.random.default_rng(SEMENTE)
    faltam = NEGATIVOS_POR_POSITIVO * int(treino.rotulos.sum()) - int((treino.rotulos == 0).sum())
    novos = []
    for i in rng.permutation(np.flatnonzero(rotulos == 0)):
        if pacientes["train"][i] in bloqueados:
            continue
        chave = hash_imagem(imagens[i])
        if chave in vistos:
            continue
        novos.append(i)
        vistos.add(chave)
        if len(novos) == faltam:
            break
    if len(novos) != faltam:
        raise ValueError("Negativos elegíveis insuficientes.")
    treino.imagens = np.concatenate([treino.imagens, imagens[novos]])
    treino.rotulos = np.concatenate([treino.rotulos, rotulos[novos]])
    treino.indices = np.concatenate([treino.indices, novos])
    grupos["train"].update(pacientes["train"][i] for i in novos)
    if grupos["train"] & grupos["val"] or grupos["train"] & grupos["test"] or grupos["val"] & grupos["test"]:
        raise ValueError("Há pacientes compartilhados na comparação.")
    auditoria = {
        "pacientes_compartilhados_antes": teste.pacientes_excluidos,
        "exames_excluidos_do_teste": teste.exames_excluidos_por_paciente,
        "negativos_adicionados": len(novos),
        "particoes": {s: {"exames": len(ds), "positivos": int(ds.rotulos.sum()),
                          "pacientes": len(grupos[s])} for s, ds in datasets.items()},
    }
    return datasets, auditoria


def executar():
    torch.manual_seed(SEMENTE)
    torch.set_num_threads(4)
    device = torch.device("cuda" if torch.cuda.is_available() else
                          "mps" if torch.backends.mps.is_available() else "cpu")
    datasets, auditoria = preparar_comparacao(baixar())
    print(auditoria, flush=True)
    loaders = criar_loaders(datasets)
    referencia, limiar_ref = carregar_prototipo(RESULTADOS, "cnn", device)
    candidata = cnn_simples().to(device)
    limiar, historico = ajustar(candidata, loaders, device, "cnn", epocas=EPOCAS_CANDIDATA)

    validacao = {}
    for nome, modelo in (("referencia", referencia), ("candidata", candidata)):
        escores, rotulos = avaliar_escores(modelo, loaders["val"], device)
        validacao[nome] = float(average_precision_score(rotulos, escores))
    escolhido = max(validacao, key=validacao.get)
    print(f"Escolha pela AP de validação: {escolhido} {validacao}", flush=True)

    comparacao = {}
    predicoes = {}
    for nome, modelo, corte in (("referencia", referencia, limiar_ref),
                                 ("candidata", candidata, limiar)):
        escores, rotulos = avaliar_escores(modelo, loaders["test"], device)
        comparacao[nome] = metricas_teste(rotulos, escores, corte, historico if nome == "candidata" else [])
        predicoes[nome] = escores
    registro = {"auditoria": auditoria, "ap_validacao": validacao, "escolha_validacao": escolhido,
                "teste": comparacao, "epocas": EPOCAS_CANDIDATA, "semente": SEMENTE,
                "torch": str(torch.__version__), "dispositivo": str(device)}
    torch.save({"estado": candidata.cpu().state_dict(), "limiar": limiar}, RESULTADOS / "cnn_ampliada.pt")
    (RESULTADOS / "comparacao_cnn.json").write_text(json.dumps(registro, indent=2) + "\n")
    with (RESULTADOS / "predicoes_comparacao_cnn.csv").open("w", newline="") as arquivo:
        writer = csv.writer(arquivo, lineterminator="\n")
        writer.writerow(["indice_oficial", "rotulo", *predicoes])
        writer.writerows(zip(datasets["test"].indices, rotulos, *predicoes.values()))
    return registro


if __name__ == "__main__":
    executar()
