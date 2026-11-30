"""Canais da BemTV: um feed RSS para cada categoria de notícia e para cada tipo de entretenimento.

Chamado pelo coletor.py a cada atualização. Gera:
  site/feeds/<canal>.xml   um RSS por canal (para o letreiro ou widget de RSS do SignX)
  site/feeds/tudo.xml      todas as notícias juntas (site/feed.xml é igual, para quem já usava)
  site/canais.json         lista dos canais, usada pela página canais.html

O entretenimento troca sozinho todo dia: cada feed mostra um grupo diferente do banco
(site/entretenimento.json). Datas, cotação e tempo são calculados ou buscados na hora.
"""
import email.utils
import json
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

MEDIA = "http://search.yahoo.com/mrss/"
ET.register_namespace("media", MEDIA)
POR_DIA = 12  # itens em cada feed de entretenimento


# ---------- Cotação (AwesomeAPI, grátis e sem chave) ----------
def cotacao(baixar):
    """AwesomeAPI (comercial, com variação do dia); se ela recusar, Frankfurter (Banco Central Europeu)."""
    try:
        d = json.loads(baixar("https://economia.awesomeapi.com.br/json/last/USD-BRL,EUR-BRL"))
        moeda = lambda k: {"valor": round(float(d[k]["bid"]), 2), "variacao": round(float(d[k]["pctChange"]), 2)}
        return {"dolar": moeda("USDBRL"), "euro": moeda("EURBRL"), "em": d["USDBRL"]["create_date"][:16]}
    except Exception as e:
        print(f"  ! cotação (AwesomeAPI) falhou: {e}")
    try:
        ini = (date.today() - timedelta(days=10)).isoformat()
        def moeda(base):
            serie = json.loads(baixar(f"https://api.frankfurter.dev/v1/{ini}..?base={base}&symbols=BRL"))["rates"]
            dias = sorted(serie)
            hoje, antes = serie[dias[-1]]["BRL"], serie[dias[-2]]["BRL"]
            return {"valor": round(hoje, 2), "variacao": round((hoje / antes - 1) * 100, 2)}, dias[-1]
        dolar, dia = moeda("USD")
        euro, _ = moeda("EUR")
        return {"dolar": dolar, "euro": euro, "em": dia + " 16:00"}
    except Exception as e:
        print(f"  ! cotação (Frankfurter) falhou: {e}")
        return None


# ---------- Datas: quanto falta para cada data que movimenta o comércio ----------
def pascoa(ano):
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    mes = (h + l - 7 * m + 90) // 25
    return date(ano, mes, (h + l - 7 * m + 33 * mes + 19) % 32)


def enesimo(ano, mes, dia_semana, n):
    """n-ésimo dia da semana do mês (segunda=0 … domingo=6)."""
    primeiro = date(ano, mes, 1)
    return primeiro + timedelta(days=(dia_semana - primeiro.weekday()) % 7 + 7 * (n - 1))


def datas_do_ano(ano):
    p = pascoa(ano)
    return [
        (date(ano, 1, 1), "Ano Novo"), (p - timedelta(days=47), "Carnaval"), (p, "Páscoa"),
        (date(ano, 4, 21), "Tiradentes"), (date(ano, 5, 1), "Dia do Trabalhador"),
        (enesimo(ano, 5, 6, 2), "Dia das Mães"), (date(ano, 6, 12), "Dia dos Namorados"),
        (p + timedelta(days=60), "Corpus Christi"), (date(ano, 6, 24), "São João"),
        (enesimo(ano, 8, 6, 2), "Dia dos Pais"), (date(ano, 9, 7), "Independência do Brasil"),
        (date(ano, 9, 15), "Dia do Cliente"), (date(ano, 10, 12), "Dia das Crianças e de N. Sra. Aparecida"),
        (date(ano, 10, 15), "Dia do Professor"), (date(ano, 11, 2), "Finados"),
        (date(ano, 11, 15), "Proclamação da República"), (date(ano, 11, 20), "Dia da Consciência Negra"),
        (enesimo(ano, 11, 3, 4) + timedelta(days=1), "Black Friday"), (date(ano, 12, 25), "Natal"),
    ]


def proximas_datas(hoje, n=8):
    todas = sorted(datas_do_ano(hoje.year) + datas_do_ano(hoje.year + 1))
    saida = []
    for d, nome in todas:
        if d >= hoje:
            saida.append({"nome": nome, "data": d.isoformat(), "faltam": (d - hoje).days})
    return saida[:n]


def frase_data(x):
    quando = date.fromisoformat(x["data"]).strftime("%d/%m")
    if x["faltam"] == 0:
        return f"Hoje é {x['nome']}!"
    if x["faltam"] == 1:
        return f"Amanhã é {x['nome']} ({quando})"
    return f"Faltam {x['faltam']} dias para {x['nome']} ({quando})"


# ---------- RSS ----------
def gravar(caminho, titulo, descricao, itens, gerado):
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    for k, v in (("title", titulo), ("link", "https://www.instagram.com/bemtv.midia/"), ("description", descricao),
                 ("language", "pt-BR"), ("lastBuildDate", email.utils.format_datetime(gerado)), ("ttl", "30")):
        ET.SubElement(ch, k).text = v
    for i in itens:
        e = ET.SubElement(ch, "item")
        ET.SubElement(e, "title").text = i["titulo"]
        ET.SubElement(e, "description").text = i.get("texto", "")
        if i.get("link"):
            ET.SubElement(e, "link").text = i["link"]
        ET.SubElement(e, "guid", isPermaLink="false").text = i["guid"]
        ET.SubElement(e, "pubDate").text = email.utils.format_datetime(i.get("data") or gerado)
        foto = i.get("foto") or ""
        if foto.startswith("http"):
            ET.SubElement(e, "enclosure", url=foto, type="image/jpeg", length="0")
            ET.SubElement(e, f"{{{MEDIA}}}content", url=foto, medium="image")
    ET.ElementTree(rss).write(caminho, encoding="utf-8", xml_declaration=True)


def item_noticia(n, prefixo=""):
    credito = f" Foto: {n['foto']['credito']}." if n.get("foto") else ""
    return {
        "titulo": prefixo + n["titulo"],
        "texto": f"{n['resumo']} (Fonte: {n['fonte']}){credito}".strip(),
        "link": n["link"], "guid": n["id"], "data": datetime.fromisoformat(n["data"]),
        "foto": (n.get("foto") or {}).get("url"),
    }


def do_dia(lista, hoje):
    """Um grupo diferente a cada dia, dando a volta no banco."""
    ini = (hoje.toordinal() * 5) % len(lista)
    return [lista[(ini + k) % len(lista)] for k in range(min(POR_DIA, len(lista)))]


ENTRETENIMENTO = {
    "quiz": ("Quiz", "Pergunta com três opções e a resposta",
             lambda x: (x["pergunta"], "  ".join(f"{'abc'[k]}) {o}" for k, o in enumerate(x["opcoes"]))
                        + f"  |  Resposta: {'abc'[x['certa']]}) {x['opcoes'][x['certa']]}. {x.get('explica', '')}")),
    "curiosidade": ("Curiosidades", "Você sabia?", lambda x: (f"Você sabia? ({x['tema']})", x["texto"])),
    "dica": ("Dicas", "Saúde, segurança, casa, dinheiro e negócios", lambda x: (f"Dica: {x['titulo']}", x["texto"])),
    "pergunta": ("Pergunta para o público", "Para responder no @bemtv.midia",
                 lambda x: (x["pergunta"], "Responda no Instagram @bemtv.midia")),
    "ditado": ("Ditados populares", "Sabedoria do povo", lambda x: (x["texto"], "Ditado popular")),
}


def gerar(site, cfg, dados, gerado):
    pasta = site / "feeds"
    pasta.mkdir(parents=True, exist_ok=True)
    hoje = gerado.date()
    noticias = dados["noticias"]
    lista = {"noticias": [], "entretenimento": [], "servicos": []}

    def canal(grupo, ident, nome, descricao, itens, tela):
        gravar(pasta / f"{ident}.xml", f"BemTV · {nome}", descricao, itens, gerado)
        lista[grupo].append({"id": ident, "nome": nome, "descricao": descricao, "itens": len(itens),
                             "tela": tela, "rss": f"feeds/{ident}.xml"})

    for ident, c in cfg["categorias"].items():
        itens = [item_noticia(n) for n in noticias if n["categoria"] == ident]
        canal("noticias", ident, c["nome"], c["descricao"], itens, f"index.html?canal={ident}")

    banco = json.loads((site / "entretenimento.json").read_text())
    for ident, (nome, descricao, formato) in ENTRETENIMENTO.items():
        itens = []
        for k, x in enumerate(do_dia(banco.get(ident, []), hoje) if banco.get(ident) else []):
            titulo, texto = formato(x)
            itens.append({"titulo": titulo, "texto": texto, "guid": f"{ident}-{hoje.isoformat()}-{k}"})
        canal("entretenimento", ident, nome, descricao, itens, f"index.html?canal={ident}")

    canal("servicos", "datas", "Contagem regressiva", "Quanto falta para as datas que movimentam o comércio",
          [{"titulo": frase_data(x), "texto": "Prepare-se!", "guid": f"datas-{hoje.isoformat()}-{k}"}
           for k, x in enumerate(proximas_datas(hoje))], "index.html?canal=datas")

    itens = []
    cot = dados.get("cotacao")
    if cot:
        for k, nome in (("dolar", "Dólar"), ("euro", "Euro")):
            v = cot[k]
            itens.append({"titulo": f"{nome}: R$ {v['valor']:.2f}".replace(".", ","),
                          "texto": f"Variação: {v['variacao']:+.2f}%. Atualizado em {cot['em']}".replace(".", ",", 1),
                          "guid": f"cotacao-{k}-{cot['em']}"})
    canal("servicos", "cotacao", "Dólar e euro", "Cotação do dia", itens, "index.html?canal=cotacao")

    itens = []
    cl = dados.get("clima")
    if cl:
        itens.append({"titulo": f"Agora em {cl['cidade']}: {cl['agora']}°C", "texto": "Fonte: Open-Meteo",
                      "guid": f"tempo-agora-{gerado.isoformat(timespec='hours')}"})
        for k, d in enumerate(cl["dias"]):
            nome = ["Hoje", "Amanhã"][k] if k < 2 else date.fromisoformat(d["data"]).strftime("%d/%m")
            itens.append({"titulo": f"{nome}: máxima {d['max']}°, mínima {d['min']}°",
                          "texto": f"Chance de chuva: {d['chuva'] or 0}%", "guid": f"tempo-{d['data']}"})
    canal("servicos", "tempo", "Tempo em Cunha", "Agora e próximos 3 dias", itens, "index.html?canal=tempo")

    tudo = [item_noticia(n, cfg["categorias"][n["categoria"]]["nome"].upper() + " · ") for n in noticias]
    for destino in (pasta / "tudo.xml", site / "feed.xml"):
        gravar(destino, cfg["canal"], "Todas as notícias", tudo, gerado)

    especiais = [
        {"id": "mix", "nome": "Mix completo", "descricao": "Notícias e entretenimento alternados", "tela": "index.html?canal=mix", "rss": "feeds/tudo.xml"},
        {"id": "diversao", "nome": "Só entretenimento", "descricao": "Quiz, curiosidade, dica, ditado e pergunta", "tela": "index.html?canal=diversao", "rss": None},
    ]
    (site / "canais.json").write_text(json.dumps(
        {"gerado_em": gerado.isoformat(timespec="minutes"), "especiais": especiais, **lista}, ensure_ascii=False, indent=1))
