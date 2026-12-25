#!/usr/bin/env python3
"""Cria lista.m3u: canais + séries + filmes. Só usa a biblioteca padrão do Python 3."""
import json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
UA = {"User-Agent": "minha-lista-iptv/1.0"}


def descarregar(url, tentativas=3):
    for n in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            erro = e
            time.sleep(3 * (n + 1))
    raise RuntimeError(f"{url}: {erro}")


def pares(texto):
    """Devolve (linha EXTINF, endereço) de uma lista m3u."""
    info = None
    for linha in texto.splitlines():
        linha = linha.strip()
        if linha.startswith("#EXTINF"):
            info = linha
        elif linha.startswith("http") and info:
            yield info, linha
            info = None


def canais(cfg):
    fontes = re.compile("|".join(cfg["fontes_oficiais"]))
    paises, grupos, vistos = cfg["paises"], {}, set()
    for info, url in pares(descarregar(cfg["origem"])):
        m = re.search(r'group-title="([^"]*)"', info)
        servidor = urllib.parse.urlparse(url).hostname or ""
        if not m or m[1] not in paises or url in vistos or not fontes.search(servidor):
            continue
        vistos.add(url)
        info = re.sub(r' tvg-chno="[^"]*"', "", info)
        info = info.replace(m[0], f'group-title="{paises[m[1]]}"')
        grupos.setdefault(m[1], []).append((info, url))
    return [x for p in paises for x in grupos.get(p, [])]


def videos(item_id):
    """Melhor ficheiro mp4 de cada vídeo de um item do Internet Archive."""
    meta = json.loads(descarregar(f"https://archive.org/metadata/{item_id}"))
    fich = [f["name"] for f in meta.get("files", []) if f["name"].lower().endswith(".mp4")]
    bons = [f for f in fich if not re.search(r"(_512kb|\.ia)\.mp4$", f, re.I)] or fich
    return [f"https://archive.org/download/{item_id}/{urllib.parse.quote(f)}" for f in sorted(bons)]


def entrada(titulo, grupo, item_id, url):
    logo = f"https://archive.org/services/img/{item_id}"
    return f'#EXTINF:-1 tvg-logo="{logo}" group-title="{grupo}",{titulo}', url


def catalogo(cat):
    saida, falhas = [], []
    for serie in cat["series"]:
        n = 0
        for item in serie["itens"]:
            try:
                urls = videos(item)
                if not urls:
                    raise RuntimeError("sem mp4")
            except Exception as e:
                falhas.append(f"{serie['nome']} / {item}: {e}")
                n += 1
                continue
            for u in urls:
                n += 1
                saida.append(entrada(f"{serie['nome']} - {serie.get('parte', 'Episódio')} {n:02d}",
                                     f"Série: {serie['nome']}", item, u))
    for f in cat["filmes"]:
        try:
            urls = videos(f["item"])
            if "ficheiro" in f:
                urls = [u for u in urls if f["ficheiro"] in urllib.parse.unquote(u)]
            if not urls:
                raise RuntimeError("sem mp4")
        except Exception as e:
            falhas.append(f"{f['nome']}: {e}")
            continue
        if not f.get("partes"):
            urls = urls[:1]
        for n, u in enumerate(urls, 1):
            nome = f["nome"] + (f" - Parte {n}" if len(urls) > 1 else "")
            saida.append(entrada(nome, f.get("grupo", "Filmes"), f["item"], u))
    return saida, falhas


def main():
    cfg = json.loads((AQUI / "canais.json").read_text(encoding="utf-8"))
    cat = json.loads((AQUI / "filmes-e-series.json").read_text(encoding="utf-8"))
    meus = list(pares((AQUI / "meus-canais.m3u").read_text(encoding="utf-8")))
    tv = canais(cfg)
    vod, falhas = catalogo(cat)
    for f in falhas:
        print("AVISO:", f)
    # Se uma origem falhar, não estraga a lista que já estava a funcionar.
    if len(tv) < 50 or len(vod) < 10:
        sys.exit(f"Poucos resultados ({len(tv)} canais, {len(vod)} vídeos): lista anterior mantida.")
    linhas = ["#EXTM3U"] + [x for par in meus + tv + vod for x in par]
    (AQUI / "lista.m3u").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"{len(meus)} meus + {len(tv)} canais + {len(vod)} vídeos -> lista.m3u")


if __name__ == "__main__":
    main()
