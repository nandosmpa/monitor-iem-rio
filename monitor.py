#!/usr/bin/env python3
"""Monitor de ingressos do IEM Rio 2027 (só biblioteca padrão do Python 3.9+).

Fontes: página oficial da ESL e RSS do Dust2 Brasil. Avisos: ntfy (celular).
NÃO acessa o Ticketmaster: os termos de uso deles proíbem crawling.

  python monitor.py              uma verificação
  python monitor.py --loop 120   verifica a cada 120 s (mínimo 60)
  python monitor.py --teste      envia um aviso de teste
"""
import argparse, json, os, re, sys, time, unicodedata, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

URL_ESL = os.getenv("URL_ESL", "https://pro.eslgaming.com/tour/cs/rio/")
URL_RSS = os.getenv("URL_RSS", "https://www.dust2.com.br/rss")
NTFY = os.getenv("NTFY_SERVIDOR", "https://ntfy.sh")
TOPICO = os.getenv("NTFY_TOPICO", "").strip()
COMPRA = "https://www.ticketmaster.com.br/event/iem-rio-2027"
ESTADO = Path(os.getenv("ARQUIVO_ESTADO", Path(__file__).with_name("estado.json")))
BRT = timezone(timedelta(hours=-3))
FALHAS_PARA_AVISAR = 3

TITULO = re.compile(r"(day ticket|ticket add-?on)$", re.I)
FECHADO = re.compile(r"^(sold out|esgotado|coming soon|em breve)$", re.I)
ABERTO = re.compile(r"^(get|buy) (tickets?|now)$|^comprar( ingressos?)?$", re.I)


def log(msg, verde=False):
    txt = f"[{datetime.now(BRT):%H:%M:%S}] {msg}"
    print(f"\033[92m{txt}\033[0m" if verde else txt, flush=True)


def baixar(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "monitor-iem-rio/1.0 (uso pessoal)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def avisar(titulo, msg, link=COMPRA, prioridade=5):
    if not TOPICO:
        log("AVISO: NTFY_TOPICO não definido; nada foi enviado ao celular.")
        return
    corpo = json.dumps({"topic": TOPICO, "title": titulo, "message": msg,
                        "priority": prioridade, "click": link,
                        "tags": ["tickets"]}).encode()
    req = urllib.request.Request(NTFY, data=corpo,
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).close()


class Pagina(HTMLParser):
    """Transforma a página em uma sequência de ('titulo'|'texto', valor)."""
    def __init__(self):
        super().__init__()
        self.itens, self.titulo, self.pular = [], None, 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.pular += 1
        elif re.fullmatch(r"h[1-6]", tag):
            self.titulo = []

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.pular = max(0, self.pular - 1)
        elif re.fullmatch(r"h[1-6]", tag) and self.titulo is not None:
            self.itens.append(("titulo", " ".join(" ".join(self.titulo).split())))
            self.titulo = None

    def handle_data(self, data):
        data = " ".join(data.split())
        if not data or self.pular:
            return
        if self.titulo is not None:
            self.titulo.append(data)
        else:
            self.itens.append(("texto", data))


def ler_ingressos(html):
    """{nome: 'aberto' | 'fechado'}"""
    p = Pagina()
    p.feed(html)
    res, atual, vistos = {}, None, {}
    for tipo, txt in p.itens:
        if tipo == "titulo" and TITULO.search(txt):
            vistos[txt] = vistos.get(txt, 0) + 1
            atual = txt if vistos[txt] == 1 else f"{txt} (#{vistos[txt]})"
        elif atual and (FECHADO.match(txt) or ABERTO.match(txt)):
            res[atual] = "fechado" if FECHADO.match(txt) else "aberto"
            atual = None
    if not res:
        raise ValueError("nenhum ingresso reconhecido na página da ESL")
    return res


def arrumar(s):
    """O RSS pode vir com acentos codificados duas vezes ('NÃ£o')."""
    for cod in ("latin-1", "cp1252"):
        try:
            return s.encode(cod).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return s


def ler_noticias(xml):
    """[(id, título, link)] das notícias sobre ingressos do IEM Rio."""
    res = []
    for i in ET.fromstring(xml).iter("item"):
        tit = arrumar(i.findtext("title") or "")
        txt = f"{tit} {arrumar(i.findtext('description') or '')}".lower()
        txt = unicodedata.normalize("NFD", txt).encode("ascii", "ignore").decode()
        if re.search(r"\biem\b|farmasi", txt) and re.search(r"ingresso|\blote|bilhete", txt):
            link = i.findtext("link") or URL_RSS
            res.append((i.findtext("guid") or link, tit, link))
    return res


def checar_esl(est):
    novo = ler_ingressos(baixar(URL_ESL).decode("utf-8", "replace"))
    antes = est.get("ingressos")
    abertos = [n for n, s in novo.items() if s == "aberto"]
    if antes is None:
        avisar("Monitor IEM Rio ligado",
               "Na página da ESL agora:\n" + "\n".join(
                   f"{'ABERTO' if s == 'aberto' else 'esgotado'}: {n}"
                   for n, s in novo.items()), prioridade=3)
        log(f"monitor iniciado ({len(abertos)} abertos)")
    else:
        liberados = [n for n in abertos if antes.get(n) != "aberto"]
        if liberados:
            log("*** INGRESSOS DISPONIVEIS ***", verde=True)
            for n in liberados:
                print(f"   {n}")
            print(f"   {COMPRA}", flush=True)
            avisar("INGRESSOS IEM RIO DISPONÍVEIS", "\n".join(liberados))
        else:
            log(f"nada novo ({len(abertos)} abertos na ESL)")
    est["ingressos"] = novo


def checar_noticias(est):
    achadas = ler_noticias(baixar(URL_RSS))
    vistas = est.setdefault("noticias", [])
    for id_, tit, link in achadas:
        if id_ not in vistas:
            log(f"notícia: {tit}", verde=True)
            avisar("Notícia sobre ingressos IEM Rio", f"{tit}\n{link}", link, 4)
            vistas.append(id_)
    est["noticias"] = vistas[-50:]


def rodada():
    est = json.loads(ESTADO.read_text("utf-8")) if ESTADO.exists() else {}
    original = json.dumps(est, sort_keys=True)
    for nome, func in (("ESL", checar_esl), ("Dust2", checar_noticias)):
        falhas = est.setdefault("falhas", {})
        try:
            func(est)
            if falhas.get(nome, 0) >= FALHAS_PARA_AVISAR:
                avisar("Monitor IEM Rio", f"{nome} voltou a responder.", prioridade=2)
            falhas[nome] = 0
        except Exception as e:
            n = falhas.get(nome, 0) + 1
            log(f"erro em {nome} ({n}x): {e}")
            try:
                if n == FALHAS_PARA_AVISAR:
                    avisar("Monitor IEM Rio com problema",
                           f"{nome} falhou {n} vezes seguidas: {e}", prioridade=4)
                falhas[nome] = min(n, FALHAS_PARA_AVISAR)
            except Exception as e2:
                log(f"erro ao avisar: {e2}")
    # sinal de vida semanal
    semana = f"{datetime.now(BRT):%G-S%V}"
    if est.get("semana") != semana:
        try:
            if est.get("semana"):
                avisar("Monitor IEM Rio", "Sigo ativo.", prioridade=2)
            est["semana"] = semana
        except Exception as e:
            log(f"erro no sinal de vida: {e}")
    if json.dumps(est, sort_keys=True) != original:
        ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--loop", type=int, metavar="SEGUNDOS")
    a.add_argument("--teste", action="store_true")
    a = a.parse_args()
    if a.teste:
        if not TOPICO:
            sys.exit("Defina NTFY_TOPICO primeiro.")
        avisar("Teste do monitor IEM Rio", "Se você leu isto, os avisos funcionam.")
        log("teste enviado")
    elif a.loop:
        try:
            while True:
                rodada()
                time.sleep(max(60, a.loop))
        except KeyboardInterrupt:
            log("encerrado")
    else:
        rodada()
