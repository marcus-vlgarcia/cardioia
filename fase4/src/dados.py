"""Prepara as partições oficiais do ChestMNIST para a tarefa de cardiomegalia."""

import csv
import hashlib
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
import torch

RAIZ = Path(__file__).resolve().parents[1]
DADOS = RAIZ / ".dados"
RESULTADOS = RAIZ / "resultados"
URL = "https://zenodo.org/records/10519652/files/chestmnist_64.npz?download=1"
MD5 = "9de6cd0b934ebb5b7426cfba5efbae16"
SEMENTE = 42
COLUNA_CARDIOMEGALIA = 1
TAMANHO_ORIGEM = 64
TAMANHO = 56
URL_INDICE = (
    "https://drive.usercontent.google.com/download?"
    "id=1eY4En_i6XYWzwzXxI2JKDsFspW-ho__I&export=download&confirm=t"
)
SHA_INDICE = "3cfe66207037f1f99b1bf457f1f009b0cfc2346ea7a710505a23e02c8ff492e9"
PARTICOES = ("train", "val", "test")
CLASSES = ("Sem rótulo de cardiomegalia", "Com rótulo de cardiomegalia")


def hash_arquivo(path, algoritmo):
    with path.open("rb") as arquivo:
        return hashlib.file_digest(arquivo, algoritmo).hexdigest()


def baixar_verificado(url, destino, algoritmo, esperado):
    if destino.exists():
        if hash_arquivo(destino, algoritmo) != esperado:
            raise ValueError(f"Remova o arquivo incompleto ou alterado: {destino}")
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino.parent) as pasta:
        temporario = Path(pasta) / destino.name
        subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
                        "--retry", "2", "--connect-timeout", "15", "--max-time", "1800",
                        "--output", str(temporario), url], check=True)
        if hash_arquivo(temporario, algoritmo) != esperado:
            raise ValueError("O arquivo baixado não confere com o checksum esperado.")
        temporario.replace(destino)
    return destino


def baixar():
    return baixar_verificado(URL, DADOS / "chestmnist_64.npz", "md5", MD5)


def preparar_imagem(imagem):
    """Converte para RGB e redimensiona proporcionalmente com fundo preto."""
    imagem = imagem.convert("RGB")
    if imagem.size != (TAMANHO, TAMANHO):
        escala = TAMANHO / max(imagem.size)
        imagem = imagem.resize(tuple(max(1, round(lado * escala)) for lado in imagem.size),
                               Image.Resampling.BILINEAR)
    tela = Image.new("RGB", (TAMANHO, TAMANHO))
    tela.paste(imagem, tuple((TAMANHO - lado) // 2 for lado in imagem.size))
    return torch.from_numpy(np.array(tela)).permute(2, 0, 1).float() / 255


def indices_particao(rotulos, split, negativos_por_positivo=4):
    rng = np.random.default_rng(SEMENTE + PARTICOES.index(split))
    if split == "train":
        positivos = np.flatnonzero(rotulos == 1)
        negativos = np.flatnonzero(rotulos == 0)
        indices = np.concatenate([positivos, rng.choice(negativos, negativos_por_positivo * len(positivos), replace=False)])
    else:
        indices = rng.choice(len(rotulos), min(8000, len(rotulos)), replace=False)
    return rng.permutation(indices)


class Radiografias(torch.utils.data.Dataset):
    def __init__(self, arquivo, split):
        with np.load(arquivo, allow_pickle=False) as fonte:
            imagens = fonte[f"{split}_images"]
            rotulos = fonte[f"{split}_labels"][:, COLUNA_CARDIOMEGALIA]
        if imagens.shape != (len(rotulos), TAMANHO_ORIGEM, TAMANHO_ORIGEM) or not np.isin(rotulos, [0, 1]).all():
            raise ValueError("Formato ou rótulos incompatíveis com ChestMNIST 64.")
        self.indices = indices_particao(rotulos, split)
        self.hashes_teste_anterior = set()
        if split == "test":
            # Exclui tanto os índices já avaliados como cópias exatas desses exames.
            self.hashes_teste_anterior = {hash_imagem(img) for img in imagens[self.indices]}
            self.indices = np.setdiff1d(np.arange(len(rotulos)), self.indices)
        self.imagens = imagens[self.indices]
        self.rotulos = rotulos[self.indices]
        self.total_oficial = len(rotulos)

    def __len__(self):
        return len(self.rotulos)

    def __getitem__(self, idx):
        imagem = preparar_imagem(Image.fromarray(self.imagens[idx]))
        return imagem, int(self.rotulos[idx])


def hash_imagem(imagem):
    return hashlib.sha256(imagem.tobytes()).digest()


def ler_pacientes(datasets):
    caminho = baixar_verificado(URL_INDICE, DADOS / "chestmnist_split_info.csv", "sha256", SHA_INDICE)
    pacientes = {split: {} for split in datasets}
    with caminho.open(newline="") as arquivo:
        for linha in csv.DictReader(arquivo):
            particao = pacientes[linha["split"]]
            indice = int(linha["index"])
            paciente, separador, exame = linha["image_id"].partition("_")
            if indice in particao or not (paciente.isdigit() and separador and exame.isdigit()):
                raise ValueError("Identificador ou índice de origem inválido.")
            particao[indice] = paciente
    for split, ds in datasets.items():
        if pacientes[split].keys() != set(range(ds.total_oficial)):
            raise ValueError(f"Índice oficial incompleto em {split}.")
    return pacientes


def selecionar(ds, posicoes):
    ds.imagens = ds.imagens[posicoes]
    ds.rotulos = ds.rotulos[posicoes]
    ds.indices = ds.indices[posicoes]


def carregar_particoes(arquivo):
    datasets = {split: Radiografias(arquivo, split) for split in PARTICOES}
    vistos = set()
    for ds in datasets.values():
        vistos.update(ds.hashes_teste_anterior)
        manter = np.zeros(len(ds), dtype=bool)
        for i, img in enumerate(ds.imagens):
            chave = hash_imagem(img)
            if chave not in vistos:
                manter[i] = True
                vistos.add(chave)
        selecionar(ds, manter)

    pacientes = ler_pacientes(datasets)
    grupos = {split: {pacientes[split][i] for i in ds.indices}
              for split, ds in datasets.items()}
    if grupos["train"] & grupos["val"]:
        raise ValueError("Há pacientes compartilhados entre treino e validação.")
    teste = datasets["test"]
    compartilhados = grupos["test"] & (grupos["train"] | grupos["val"])
    manter = [pacientes["test"][i] not in compartilhados for i in teste.indices]
    teste.exames_excluidos_por_paciente = len(manter) - sum(manter)
    teste.pacientes_excluidos = len(compartilhados)
    selecionar(teste, np.asarray(manter, dtype=bool))
    return datasets
