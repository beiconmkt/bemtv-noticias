#!/usr/bin/env python3
"""BemTV Notícias: coleta RSS de Cunha, região, Brasil e mundo e gera
site/noticias.json (lido pela tela das TVs) e site/feed.xml (RSS próprio
para o letreiro/ticker do software de telas).

Uso:  python3 coletor.py
Opcional: defina ANTHROPIC_API_KEY para o Claude reescrever títulos e resumos.
Só usa a biblioteca padrão do Python; o pacote `anthropic` só é preciso para a IA.
"""
import email.utils
import gzip
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

import canais

RAIZ = Path(__file__).resolve().parent
SITE = RAIZ / "site"
CACHE_IA = RAIZ / "cache_ia.json"
# identificação com contato (o Wikimedia pede; a Agência Brasil recusa alguns formatos)
UA = "Mozilla/5.0 (compatible; BemTVNoticias/1.0; +https://github.com/beiconmkt/bemtv-noticias)"
BRT = timezone(timedelta(hours=-3))
CFG = json.loads((RAIZ / "config.json").read_text())
CATEGORIAS = list(CFG["categorias"])  # os canais de notícias, definidos no config.json
ROTULOS = {k: v["nome"] for k, v in CFG["categorias"].items()}


def log(*a):
    print(*a, file=sys.stderr)


def baixar(url, timeout=30, tentativas=3):
    """Baixa com novas tentativas: os servidores do GitHub são compartilhados e às vezes
    levam "muitos pedidos" (429) ou demoram a responder."""
    for n in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                dados = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or n == tentativas - 1:
                raise
            time.sleep(int(e.headers.get("Retry-After") or 0) or 4 * (n + 1))
        except (urllib.error.URLError, TimeoutError, OSError):
            if n == tentativas - 1:
                raise
            time.sleep(4 * (n + 1))
    if dados[:2] == b"\x1f\x8b":
        dados = gzip.decompress(dados)
    return dados.lstrip(b"\xef\xbb\xbf \r\n\t")


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def limpar_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def primeira_frase(texto, max_chars=220):
    texto = texto.strip()
    if not texto:
        return ""
    m = re.match(r"(.{40,}?[.!?])(\s|$)", texto)
    frase = m.group(1) if m else texto
    if len(frase) > max_chars:
        frase = frase[:max_chars].rsplit(" ", 1)[0] + "…"
    return frase


def ler_feed(fonte):
    """Devolve a lista de itens de um feed RSS."""
    raiz = None
    for tentativa in range(2):  # uma segunda chance para falha passageira
        try:
            raiz = ET.fromstring(baixar(fonte["url"]))
            break
        except Exception as e:  # rede, XML quebrado: segue sem essa fonte
            erro = e
    if raiz is None:
        log(f"  ! falhou {fonte['nome']}: {erro}")
        return []
    itens = []
    for it in raiz.iter("item"):
        titulo = limpar_html(it.findtext("title") or "")
        link = (it.findtext("link") or "").strip()
        veiculo = (it.findtext("source") or "").strip() or fonte["nome"]
        # Google Notícias põe " - Veículo" no fim do título
        if veiculo and titulo.endswith(" - " + veiculo):
            titulo = titulo[: -len(veiculo) - 3].strip()
        subt = it.findtext("{http://www.w3.org/2005/Atom}subtitle") or ""
        desc = "" if "news.google.com" in fonte["url"] else limpar_html(it.findtext("description") or "")
        resumo = limpar_html(subt) or primeira_frase(desc)
        data = None
        if it.findtext("pubDate"):
            try:
                data = email.utils.parsedate_to_datetime(it.findtext("pubDate"))
                if data.tzinfo is None:
                    data = data.replace(tzinfo=timezone.utc)
            except Exception:
                pass
        # foto que o próprio feed manda
        foto_feed = (it.findtext("imagem-destaque") or "").strip()
        livre = bool(foto_feed)  # Agência Brasil: reprodução livre citando a fonte
        if not foto_feed:
            m = it.find("{http://search.yahoo.com/mrss/}content")
            enc = it.find("enclosure")
            if m is not None and m.get("url"):
                foto_feed = m.get("url")
            elif enc is not None and (enc.get("type") or "").startswith("image"):
                foto_feed = enc.get("url")
        titulo = re.sub(r"^(V[IÍ]DEO|FOTOS?|AO VIVO)\s*[:|-]\s*", "", titulo, flags=re.IGNORECASE)
        if not titulo or not data:
            continue
        itens.append({
            "id": hashlib.sha1((link or titulo).encode()).hexdigest()[:12],
            "categoria": fonte["categoria"],
            "titulo_original": titulo,
            "resumo_original": resumo,
            "fonte": veiculo,
            "link": link,
            "data": data.astimezone(BRT).isoformat(timespec="minutes"),
            "_dt": data,
            "_foto_feed": foto_feed,
            "_foto_livre": livre,
        })
    log(f"  {fonte['categoria']:7} {len(itens):3} itens  {fonte['nome']}")
    return itens


PALAVRAS_VAZIAS = set("a o e de da do das dos em no na nos nas um uma para por com que se ao sp apos".split())


def palavras(titulo):
    t = re.sub(r"[^a-z0-9 ]", " ", sem_acento(titulo))
    return {w for w in t.split() if w not in PALAVRAS_VAZIAS and len(w) > 2}


def repetida(titulo, vistos):
    """Mesma notícia com outro título: muitas palavras em comum."""
    p = palavras(titulo)
    for q in vistos:
        comum = len(p & q)
        if comum >= 3 and comum / max(1, min(len(p), len(q))) >= 0.5:
            return True
    vistos.append(p)
    return False


def eh_de_cunha(item, filtro):
    texto = item["titulo_original"] + " " + item["resumo_original"]
    if any(x.lower() in texto.lower() for x in filtro["excluir"]):
        return False
    return any(re.search(p, texto, re.IGNORECASE) for p in filtro["exigir"])


def eh_pesada(item, palavras):
    t = " " + sem_acento(item["titulo_original"] + " " + item["resumo_original"]) + " "
    return any(sem_acento(p) in t for p in palavras)


def classificar(itens, cfg):
    agora = datetime.now(timezone.utc)
    vistos, saida = {}, []  # repetidas são tiradas dentro de cada canal
    # Cunha primeiro: se a mesma notícia vier no g1 e no Google, fica como Cunha
    ordem = sorted(itens, key=lambda i: (CATEGORIAS.index(i["categoria"]), -i["_dt"].timestamp()))
    prioridade = [sem_acento(c) for c in cfg["regiao_prioridade"]]
    for it in ordem:
        cat = it["categoria"]
        if any(re.search(p, it["titulo_original"], re.IGNORECASE) for p in cfg.get("excluir_titulos", {}).get("padroes", [])):
            continue
        # coluna de opinião: "Nome Sobrenome: título" (comum no UOL e na Folha)
        if it["fonte"].startswith(("UOL", "Folha")) and re.match(r"^[A-ZÀ-Ú][a-zà-ú]+ (d[aeo]s? )?[A-ZÀ-Ú][a-zà-ú]+( [A-ZÀ-Ú][a-zà-ú]+)?:", it["titulo_original"]):
            continue
        if cat == "cunha" and not eh_de_cunha(it, cfg["filtro_cunha"]):
            continue
        if cat == "regiao" and eh_de_cunha(it, cfg["filtro_cunha"]):
            cat = it["categoria"] = "cunha"
        if agora - it["_dt"] > timedelta(days=cfg["categorias"][cat]["dias"]):
            continue
        if repetida(it["titulo_original"], vistos.setdefault(cat, [])):
            continue
        if cat == "regiao":
            texto = sem_acento(it["titulo_original"] + " " + it["resumo_original"])
            it["perto"] = any(c in texto for c in prioridade)
            if cfg["regiao_so_prioridade"] and not it["perto"]:
                continue
        it["pesada"] = cfg["filtro_tom"]["ativo"] and eh_pesada(it, cfg["filtro_tom"]["palavras"])
        saida.append(it)

    final = []
    for cat in CATEGORIAS:
        grupo = [i for i in saida if i["categoria"] == cat and not i["pesada"]]
        if cat == "regiao":  # cidades vizinhas de Cunha primeiro
            grupo.sort(key=lambda i: (not i.get("perto"), -i["_dt"].timestamp()))
        else:  # notícia com foto real na frente, sem deixar notícia velha
            limite = agora - timedelta(hours=36)
            veiculo = cfg.get("fotos", {}).get("fotos_do_veiculo", False)
            tem_foto = lambda i: i["_foto_livre"] or (veiculo and bool(i["_foto_feed"]))
            grupo.sort(key=lambda i: (not (tem_foto(i) and i["_dt"] > limite), -i["_dt"].timestamp()))
        final += grupo[: cfg["categorias"][cat]["max"]]
    pesadas = [i for i in saida if i["pesada"]]
    return final, pesadas


# ---------- Reescrita com o Claude (opcional) ----------

PROMPT_IA = """Você escreve as manchetes do canal de notícias da BemTV, uma rede de TVs indoor em Cunha (SP).
As telas ficam em clínicas, padarias, academias e lojas: as pessoas leem de longe, em poucos segundos.

Para cada notícia abaixo, escreva com as suas palavras (não copie a frase original):
- "titulo": de 4 a 9 palavras, direto, com o fato principal. Sem ponto final, sem aspas, sem caixa alta, sem emoji.
- "resumo": uma frase de 12 a 24 palavras que explica o que aconteceu e por que importa para quem mora na região.
- "busca_foto": de 2 a 4 palavras em inglês para achar num banco de imagens uma foto ilustrativa do assunto
  (um lugar, objeto ou cena genérica; nunca uma pessoa específica). Ex.: "flooded street rain", "Brazilian real banknotes".

Regras: use só os fatos que estão no texto; não invente número, nome, data ou opinião. Tom de vizinho bem informado:
claro, sereno, sem sensacionalismo. Escreva em português do Brasil. Devolva um item para cada id recebido.

Notícias:
"""

ESQUEMA_IA = {
    "type": "object",
    "properties": {
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "titulo": {"type": "string"},
                    "resumo": {"type": "string"},
                    "busca_foto": {"type": "string"},
                },
                "required": ["id", "titulo", "resumo", "busca_foto"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["itens"],
    "additionalProperties": False,
}


def reescrever(itens, cfg):
    cache = json.loads(CACHE_IA.read_text()) if CACHE_IA.exists() else {}
    novos = [i for i in itens if i["id"] not in cache]
    ia = cfg["reescrita_ia"]
    if novos and ia["ativo"] and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
        except ImportError:
            log("  ! pacote 'anthropic' não instalado (pip install anthropic): usando títulos originais")
        else:
            client = anthropic.Anthropic()
            for ini in range(0, len(novos), 20):
                lote = novos[ini: ini + 20]
                texto = "\n".join(
                    json.dumps({"id": i["id"], "titulo": i["titulo_original"], "texto": i["resumo_original"]}, ensure_ascii=False)
                    for i in lote
                )
                try:
                    resp = client.beta.messages.create(
                        model=ia["modelo"],
                        max_tokens=8000,
                        betas=["server-side-fallback-2026-07-01"],
                        fallbacks="default",
                        output_config={"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA_IA}},
                        messages=[{"role": "user", "content": PROMPT_IA + texto}],
                    )
                    if resp.stop_reason == "refusal":
                        log("  ! IA recusou um lote: usando títulos originais nele")
                        continue
                    corpo = next(b.text for b in resp.content if b.type == "text")
                    for r in json.loads(corpo)["itens"]:
                        cache[r["id"]] = {"titulo": r["titulo"].strip(), "resumo": r["resumo"].strip(), "busca_foto": r.get("busca_foto", "")}
                    log(f"  IA reescreveu {len(lote)} notícias")
                except Exception as e:
                    log(f"  ! IA falhou ({type(e).__name__}: {e}): usando títulos originais")
                    break
    ids = {i["id"] for i in itens}
    cache = {k: v for k, v in cache.items() if k in ids or len(cache) < 600}
    CACHE_IA.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    for i in itens:
        r = cache.get(i["id"])
        i["titulo"] = r["titulo"] if r else i["titulo_original"]
        i["resumo"] = r["resumo"] if r else i["resumo_original"]
        i["reescrita"] = bool(r)
    return {k: v.get("busca_foto") for k, v in cache.items() if v.get("busca_foto")}


# ---------- Fotos ----------
# Ordem: foto livre do feed (Agência Brasil) › fotos próprias em site/fotos/<categoria>/ ›
# foto do veículo, do feed ou da página da notícia (só se "fotos_do_veiculo" estiver ligado) › Pexels (com PEXELS_API_KEY) ›
# Wikimedia Commons (sem cadastro). Fotos de banco vão marcadas como "imagem ilustrativa".

CACHE_FOTOS = RAIZ / "cache_fotos.json"

# palavra no título › busca de foto genérica (usada quando não há IA)
TEMAS_FOTO = [
    (r"chuva|temporal|alag|enchente|transbord|desabrig|desaloj", "heavy rain street Brazil"),
    (r"deslizamento|barreira|solo cede|desaba", "landslide road Brazil"),
    (r"rodovia|estrada|dutra|tr[aâ]nsito|interdi", "highway Brazil"),
    (r"[aá]gua|abastecimento|sabesp", "water tap"),
    (r"energia|luz|tarifa|el[eé]tric", "power lines Brazil"),
    (r"d[oó]lar|bolsa|economia|fiscal|juros|infla|fazenda|imposto", "Brazilian real banknotes"),
    (r"escola|aula|educa|professor|aluno|enem", "classroom Brazil"),
    (r"sa[uú]de|vacina|hospital|covid|m[eé]dic|sus\b|ubs|esf\b", "health clinic Brazil"),
    (r"futebol|palmeiras|corinthians|flamengo|campeonato|copa|jogo", "football stadium Brazil"),
    (r"natal|natalin", "Christmas lights city"),
    (r"elei[cç]|vota|urna|candidat", "electronic ballot box Brazil"),
    (r"avi[aã]o|aeroporto|voo|jato", "airplane airport"),
    (r"turismo|feriado|viagem|pousada", "Cunha São Paulo landscape"),
    (r"cer[aâ]mica|artesanato", "Cunha ceramics"),
    (r"lavanda|lavand", "O Lavandário Cunha"),
    (r"agro|produtor|leite|fazenda|safra|planta", "farm Brazil countryside"),
    (r"show|concerto|m[uú]sica|festival|cultura", "concert stage lights"),
    (r"congresso|c[aâ]mara|senado|stf|governo|minist", "Congresso Nacional Brasília"),
    (r"china|taiwan", "Taipei skyline"),
    (r"eua|trump|washington|estados unidos", "Washington DC"),
    (r"israel|palestin|gaza", "Jerusalem old city"),
    (r"r[uú]ssia|ucr[aâ]nia|putin|zelensk", "Kyiv city"),
    (r"europa|espanha|fran[cç]a|macron", "European Parliament"),
]
PADRAO_FOTO = {"cunha": "Cunha São Paulo", "regiao": "Vale do Paraíba São Paulo",
               "brasil": "Brasília Esplanada", "mundo": "city skyline night", "economia": "Brazilian real banknotes",
               "esportes": "football stadium Brazil", "saude": "vegetables fruits market", "agro": "farm Brazil countryside",
               "cultura": "Cunha São Paulo", "tecnologia": "computer technology"}


def lugar(item, cfg):
    """Para Cunha e região, uma foto do lugar combina mais que uma foto genérica."""
    if item["categoria"] == "cunha":
        return "Cunha São Paulo"
    if item["categoria"] == "regiao":
        texto = sem_acento(item["titulo_original"] + " " + item["resumo_original"])
        for c in cfg["regiao_prioridade"]:
            if sem_acento(c) in texto:
                return c + " São Paulo"
        return "Vale do Paraíba São Paulo"
    return None


def busca_padrao(item, cfg):
    texto = sem_acento(item["titulo_original"] + " " + item["resumo_original"])
    for padrao, busca in TEMAS_FOTO:
        if re.search(sem_acento(padrao), texto):
            return busca
    if item["categoria"] == "regiao":
        for c in cfg["regiao_prioridade"]:
            if sem_acento(c) in texto:
                return c + " São Paulo"
    return PADRAO_FOTO[item["categoria"]]


USADAS = set()  # fotos já usadas nesta rodada: evita a mesma foto em várias notícias


def escolhe(lista, chave):
    """Escolhe sempre a mesma foto para a mesma notícia, sem repetir entre notícias."""
    if not lista:
        return None
    ini = int(hashlib.md5(chave.encode()).hexdigest(), 16) % len(lista)
    ordem = lista[ini:] + lista[:ini]
    for f in ordem:
        url = f["url"] if isinstance(f, dict) else f
        if url not in USADAS:
            USADAS.add(url)
            return f
    return ordem[0]


_BUSCAS = {}


def buscar_banco(fonte, busca):
    """Resultados de uma busca, guardados para não repetir o pedido ao banco de fotos."""
    k = (fonte, busca)
    if k not in _BUSCAS:
        time.sleep(1.5)  # educação com as APIs gratuitas
        _BUSCAS[k] = pexels_lista(busca) if fonte == "pexels" else commons_lista(busca)
    return _BUSCAS[k]


def pexels_lista(busca):
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
        {"query": busca, "per_page": 15, "orientation": "landscape", "size": "large"})
    req = urllib.request.Request(url, headers={"Authorization": os.environ["PEXELS_API_KEY"], "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        fotos = json.loads(r.read()).get("photos", [])
    return [{"url": f["src"]["large2x"], "credito": f"Foto: {f['photographer']} / Pexels", "ilustrativa": True} for f in fotos]


def commons_lista(busca):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": busca + " filetype:bitmap", "gsrlimit": 20, "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600,
        "iiextmetadatafilter": "Artist|LicenseShortName"})
    d = json.loads(baixar(url))
    cidade = sem_acento(busca[:-len(" São Paulo")]) if busca.endswith(" São Paulo") else ""
    boas = []
    for p in (d.get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        nome = sem_acento(p.get("title", ""))
        if ii.get("mime") != "image/jpeg" or ii.get("width", 0) < 1400 or ii.get("width", 0) < ii.get("height", 0):
            continue
        if re.search(r"mapa|map|bandeira|flag|brasao|coat|logo|diagram|locator|mosaic", nome):
            continue
        if cidade and cidade not in nome:  # busca de lugar: a foto tem que ser da cidade
            continue
        m = ii.get("extmetadata", {})
        autor = limpar_html(m.get("Artist", {}).get("value", "")) or "autor desconhecido"
        autor = re.sub(r"^(Photograph|Photo|Foto|Fotografia)\s+(by|de|por)\s+", "", autor, flags=re.I)
        autor = re.sub(r"\s*\(.*$", "", autor).strip()
        licenca = m.get("LicenseShortName", {}).get("value", "")
        boas.append({"url": ii.get("thumburl") or ii["url"],
                     "credito": f"Foto: {autor[:40]} / Wikimedia Commons ({licenca})", "ilustrativa": True})
    return boas


def foto_da_pagina(link):
    """Foto de destaque (og:image) da própria página da notícia, para quando o feed não manda."""
    if not link or "news.google.com" in link:
        return None
    link = urllib.parse.quote(link, safe=":/?&=#%+@,;~")  # endereços com acento (DW)
    html = baixar(link, timeout=15, tentativas=1)[:300000].decode("utf-8", "replace")
    for padrao in (r'<meta[^>]+property=["\']og:image["\'][^>]*content=["\']([^"\']+)',
                   r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*property=["\']og:image["\']'):
        m = re.search(padrao, html, re.IGNORECASE)
        if m and m.group(1).startswith("http"):
            return m.group(1).replace("&amp;", "&")
    return None


def fotos_locais(categoria):
    pasta = SITE / "fotos" / categoria
    if not pasta.is_dir():
        return []
    return sorted(f"fotos/{categoria}/{a.name}" for a in pasta.iterdir() if a.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))


def colocar_fotos(itens, cfg, buscas_ia):
    cache = json.loads(CACHE_FOTOS.read_text()) if CACHE_FOTOS.exists() else {}

    def foto_pagina(i):
        try:
            url = foto_da_pagina(i["link"])
        except Exception as e:
            log(f"  ! foto da página falhou ({i['fonte']}): {e}")
            return False
        if url:
            cache[i["id"]] = {"url": url, "credito": f"Foto: {i['fonte']}", "ilustrativa": False}
        return bool(url)
    usar_veiculo = cfg.get("fotos", {}).get("fotos_do_veiculo", False)
    for i in itens:
        foto = None
        if i["_foto_feed"] and i["_foto_livre"]:
            foto = {"url": i["_foto_feed"], "credito": f"Foto: {i['fonte']}", "ilustrativa": False}
        elif i["_foto_feed"] and usar_veiculo:
            foto = {"url": i["_foto_feed"], "credito": f"Foto: {i['fonte']}", "ilustrativa": False}
        elif usar_veiculo and i["id"] in cache and not cache[i["id"]].get("ilustrativa", True):
            foto = cache[i["id"]]
        elif usar_veiculo and "news.google.com" not in i["link"] and foto_pagina(i):
            foto = cache[i["id"]]
        elif fotos_locais(i["categoria"]) and i["categoria"] == "cunha":
            foto = {"url": escolhe(fotos_locais("cunha"), i["id"]), "credito": "Foto: BemTV", "ilustrativa": True}
        elif i["id"] in cache:
            foto = cache[i["id"]]
        else:
            tema = buscas_ia.get(i["id"]) or busca_padrao(i, cfg)
            if i["categoria"] == "saude" and not buscas_ia.get(i["id"]) and tema == PADRAO_FOTO["saude"]:
                tema = "vegetables fruits market"
            # Pexels é bom em temas genéricos; o Wikimedia é bom em lugares (Cunha, Aparecida…)
            tentativas = []
            if os.environ.get("PEXELS_API_KEY"):
                tentativas += [("pexels", tema), ("pexels", PADRAO_FOTO[i["categoria"]])]
            tentativas += [("commons", lugar(i, cfg) or tema), ("commons", PADRAO_FOTO[i["categoria"]])]
            for fonte, busca in tentativas:
                try:
                    foto = escolhe(buscar_banco(fonte, busca), i["id"])
                except Exception as e:
                    log(f"  ! foto ({fonte}: {busca}) falhou: {e}")
                    foto = None
                if foto:
                    foto = dict(foto, busca=busca)
                    cache[i["id"]] = foto
                    break
        if not foto:  # último recurso: qualquer foto própria
            loc = fotos_locais(i["categoria"]) or fotos_locais("geral")
            if loc:
                foto = {"url": escolhe(loc, i["id"]), "credito": "Foto: BemTV", "ilustrativa": True}
        i["foto"] = foto
    ids = {i["id"] for i in itens}
    CACHE_FOTOS.write_text(json.dumps({k: v for k, v in cache.items() if k in ids}, ensure_ascii=False, indent=1))
    log(f"  fotos: {sum(1 for i in itens if i['foto'])}/{len(itens)} notícias com foto")


# ---------- Clima (Open-Meteo, grátis e sem chave) ----------

def clima(cfg):
    c = cfg["clima"]
    url = (
        "https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,weather_code,is_day&daily=temperature_2m_max,temperature_2m_min,"
        "precipitation_probability_max,weather_code&timezone=America%2FSao_Paulo&forecast_days=3"
    ).format(**c)
    try:
        d = json.loads(baixar(url))
        return {
            "cidade": c["nome"],
            "agora": round(d["current"]["temperature_2m"]),
            "codigo": d["current"]["weather_code"],
            "dia": bool(d["current"]["is_day"]),
            "dias": [
                {"data": d["daily"]["time"][k], "max": round(d["daily"]["temperature_2m_max"][k]),
                 "min": round(d["daily"]["temperature_2m_min"][k]),
                 "chuva": d["daily"]["precipitation_probability_max"][k], "codigo": d["daily"]["weather_code"][k]}
                for k in range(len(d["daily"]["time"]))
            ],
        }
    except Exception as e:
        log(f"  ! clima falhou: {e}")
        return None


def anterior(chave):
    """Último valor bom, para quando um serviço falha: o arquivo local ou, no GitHub
    (que começa sem ele), o que já está publicado no site."""
    try:
        return json.loads((SITE / "noticias.json").read_text()).get(chave)
    except Exception:
        pass
    try:
        return json.loads(baixar(CFG["site_publicado"].rstrip("/") + "/noticias.json")).get(chave)
    except Exception:
        return None


def clima_anterior():
    return anterior("clima")


# ---------- Saída ----------

def main():
    cfg = CFG
    log("Coletando…")
    brutos = [it for f in cfg["fontes"] for it in ler_feed(f)]
    itens, pesadas = classificar(brutos, cfg)
    buscas = reescrever(itens, cfg)
    colocar_fotos(itens, cfg, buscas)
    gerado = datetime.now(BRT)
    campos = ["id", "categoria", "titulo", "resumo", "fonte", "data", "link", "reescrita", "foto"]
    dados = {
        "canal": cfg["canal"],
        "gerado_em": gerado.isoformat(timespec="minutes"),
        "clima": clima(cfg) or clima(cfg) or clima_anterior(),
        "cotacao": canais.cotacao(baixar) or anterior("cotacao"),
        "datas": canais.proximas_datas(gerado.date()),
        "noticias": [{k: i[k] for k in campos} for i in itens],
        "fora_da_tela": [{"titulo": i["titulo_original"], "fonte": i["fonte"], "motivo": "pesada"} for i in pesadas][:30],
    }
    SITE.mkdir(exist_ok=True)
    if not itens and (SITE / "noticias.json").exists():
        log("Nenhuma notícia coletada: mantendo o arquivo anterior.")
        return 1
    (SITE / "noticias.json").write_text(json.dumps(dados, ensure_ascii=False, indent=1))
    canais.gerar(SITE, cfg, dados, gerado)  # feeds RSS de cada canal
    por_cat = {c: sum(1 for i in itens if i["categoria"] == c) for c in CATEGORIAS}
    log(f"Pronto: {por_cat} · {len(pesadas)} fora da tela (pesadas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
