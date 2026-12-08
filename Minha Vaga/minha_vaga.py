from __future__ import annotations

import argparse
import csv
import email
import imaplib
import getpass
import json
import os
import re
import sys
import ssl
from contextvars import ContextVar
import conta
import sqlite3
import hashlib
import time
from tempfile import NamedTemporaryFile
from contextlib import closing
from urllib.error import HTTPError
from datetime import date, timedelta
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen


CANDIDATE = re.compile(r"\b(candidatura|processo seletivo|application|candidate|recrutamento|recruitment|entrevista|interview|vaga|posição|position|job)\b", re.I)
QUESTIONNAIRE = re.compile(r"\b(questionário|questionario|questionnaire|assessment|avaliação técnica|teste técnico|teste tecnico|coding challenge|teste online|formulário de candidatura|application form)\b", re.I)
ADVANCEMENT = re.compile(r"\b(próxima etapa|proxima etapa|next step|avançou|avancou|advance[sd]? to|entrevista agendada|interview scheduled|convite para entrevista|interview invitation|aprovad[oa]|selecionad[oa]|contratad[oa]|approved|hired|oferta de emprego|job offer|reprovad[oa]|não selecionad[oa]|nao selecionad[oa]|rejeitad[oa]|not selected|rejected|retorno sobre sua candidatura|atualização da candidatura|application update)\b", re.I)
NEW_VACANCY = re.compile(r"\b(nova vaga|novas vagas|vaga aberta|vagas abertas|vaga disponível|vaga disponivel|oportunidade de emprego|posição aberta|posicao aberta|new job|job opening|job openings|position open|we are hiring|estamos contratando|apply now)\b", re.I)
APPLICATION_END = re.compile(
    r"\bn[aã]o (?:vamos|iremos|poderemos) (?:dar continuidade|prosseguir|seguir)"
    r" (?:com (?:a )?|[àa] )sua (?:candidatura|participaç[ãa]o)\b", re.I
)
OPENING_ROLE = re.compile(
    r"\b(?:abriu (?:uma? )?(?:vaga|oportunidade)|vaga (?:de|para|em)|"
    r"oportunidades? para o cargo de)\s+([^.!?\n]{1,100})", re.I
)
HR_INTRO = re.compile(r"\b(?:faço parte|faco parte|sou) (?:do|da) "
                      r"(?:equipe de |time de )?(?:rh|recursos humanos|recrutamento)\b", re.I)
OPENING_INVITE = re.compile(r"\b(?:abriu (?:uma? )?(?:vaga|oportunidade)|quero esta vaga|"
                            r"ver vaga|envie (?:uma |sua )?candidatura|candidate-se)\b", re.I)
DIRECT_OFFER = re.compile(r"\btemos oportunidades? para o cargo de\s+\w+", re.I)
PROFILE_NOISE = re.compile(r"\b(perfil de vaga|perfil profissional|vagas recomendadas|recommended for you|com base no seu perfil|based on your profile|preferências de vaga|job preferences|atualize seu perfil|update your profile|complete seu perfil)\b", re.I)
NOISE = re.compile(r"\b(descadastrar|unsubscribe|promoção|promocao|desconto|cupom|frete grátis|frete gratis|compre agora|oferta imperdível|oferta imperdivel|newsletter|view in browser|view online|viajar|travel|cashback|fidelidade|pontos e resgate)\b", re.I)

AREAS = {
    "tecnologia": re.compile(r"\b(tecnologia|inform[aá]tica|tech|ti|information technology|software|desenvolvedor[ae]?|developer|programador[ae]?|programming|engenheir[oa] de software|software engineer|dados|data analyst|data engineer|cientista de dados|cybersegurança|cibersegurança|cybersecurity|infraestrutura|cloud|nuvem|devops|qa|quality assurance|suporte técnico|suporte de ti|product manager|produto digital|ux/ui|frontend|front[- ]end|backend|back[- ]end|full[- ]stack|inteligência artificial|machine learning)\b", re.I),
    "administrativo": re.compile(r"\b(administrativ[oa]|administração|administracao|administrative|assistente administrativo|auxiliar administrativo|(?:auxiliar|assistente) de escrit[oó]rio|office assistant|back office|recursos humanos|rh|human resources|financeiro|financial|contabilidade|accounting|faturamento|billing|compras|procurement|secretária|secretaria|secretary|recepcionista|receptionist|operations assistant|assistente de operações|assistente de operacoes|analista administrativo)\b", re.I),
}


class HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a" and not self.skip:
            self.href = dict(attrs).get("href") or ""
        if tag.lower() in {"script", "style", "svg", "iframe"}:
            self.skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and not self.skip and getattr(self, "href", "").startswith("https://"):
            self.parts.append(self.href)
            self.href = ""
        if tag.lower() in {"script", "style", "svg", "iframe"} and self.skip:
            self.skip -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def safe_print(*args: Any, file: Any = None, flush: bool = False) -> None:
    target = sys.stdout if file is None else file
    if target is None:
        return
    try:
        print(*args, file=target, flush=flush)
    except UnicodeEncodeError:
        enc = getattr(target, "encoding", None) or "utf-8"
        text = " ".join(str(a) for a in args)
        safe = text.encode(enc, errors="replace").decode(enc, errors="replace")
        print(safe, file=target, flush=flush)


def decode_header_value(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except (LookupError, UnicodeDecodeError, TypeError):
        return value


def decode_part(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        value = part.get_payload()
        return value if isinstance(value, str) else ""
    try:
        return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


# Alguns serviços enviam a folha de estilos como texto na alternativa text/plain.
CSS_SELECTOR = r"(?:[.#][\w-]+|\*|body|html|table|tbody|tr|td|th|div|span|img|p|a|h[1-6])(?:\[[^\]\n]+\]|[.#:][\w-]+)*"
CSS_RULE = re.compile(
    rf"(?<![\w-]){CSS_SELECTOR}(?:[\s,>+~]+{CSS_SELECTOR})*\s*"
    r"\{\s*[-\w]+\s*:[^{}]*\}", re.I
)
CSS_MEDIA = re.compile(r"@media\b[^{}]*\{\s*\}", re.I)
IMAGE_REF = re.compile(
    r"!\[[^\]\n]*\]\([^\n)]*\)|(?:data:image/[\w.+-]+;base64,|cid:)\S+"
    r"|https?://[^\s<>]+?\.(?:png|jpe?g|gif|webp|svg|bmp|avif)(?:[?#][^\s<>]*)?(?=\s|$)", re.I
)


def clean_body(text: str, is_html: bool) -> str:
    if is_html or re.search(r"<(?:html|style|table|body|div|img|p|a)\b[^>]*>", text, re.I):
        parser = HTMLText()
        parser.feed(text)
        parser.close()
        text = " ".join(parser.parts)
    if "{" in text:
        text = CSS_MEDIA.sub(" ", CSS_RULE.sub(" ", text))
    return IMAGE_REF.sub(" ", text).strip()


def get_body(message: Message) -> str:
    plain: list[str] = []
    html: list[str] = []
    for part in message.walk() if message.is_multipart() else [message]:
        if part.get_content_disposition() == "attachment":
            continue
        kind = part.get_content_type()
        if kind in {"text/plain", "text/html"}:
            cleaned = clean_body(decode_part(part), kind == "text/html")
            if cleaned:
                (html if kind == "text/html" else plain).append(cleaned)
    return "\n".join(plain if plain else html)


def classify(subject: str, body: str, sender: str = "") -> tuple[list[str], list[str]]:
    text = f"{subject}\n{body[:30000]}"
    text = re.sub(r"mantenha-se informado sobre sua candidatura", "", text, flags=re.I)
    if NOISE.search(subject) or PROFILE_NOISE.search(subject):
        return [], []
    display, address = parseaddr(sender)
    local, _, domain = address.casefold().rpartition("@")
    if local == "newsletter" and (domain == "thenewscc.com.br" or domain.endswith(".thenewscc.com.br")):
        return [], []
    editorial_sender = re.search(r"\b(?:newsletter|notícias|noticias|daily digest|the news)\b",
                                 f"{display} {local}".replace("_", " "), re.I)
    editorial_copy = re.search(r"\b(?:leitores|compartilhe (?:essa|esta) notícia|edição de hoje|manchetes)\b", text, re.I)
    if editorial_sender and editorial_copy and not (OPENING_INVITE.search(subject) or NEW_VACANCY.search(subject)):
        return [], []
    areas = [name for name, pattern in AREAS.items() if pattern.search(text)]
    words = re.sub(r"https?://\S+", " ", text)
    words = re.sub(r"[ \t\r\f\v]+", " ", words)
    stated_roles = [match.group(1) for match in OPENING_ROLE.finditer(words)]
    role_areas = [name for name, pattern in AREAS.items()
                  if any(pattern.search(role) for role in stated_roles)]
    direct_offer = HR_INTRO.search(words) and DIRECT_OFFER.search(words) and re.search(
        r"\b(?:sal[aá]rio|escala|hor[aá]rios dispon[ií]veis)\b", words, re.I
    )
    categories = []
    candidate_context = bool(CANDIDATE.search(text))
    if candidate_context and QUESTIONNAIRE.search(text):
        categories.append("questionario")
    if candidate_context and (ADVANCEMENT.search(text) or APPLICATION_END.search(' '.join(words.split()))):
        categories.append("avanco_candidatura")
    if categories:
        return categories, []
    if (role_areas and OPENING_INVITE.search(words)) or direct_offer:
        categories.append("vaga_nova")
        areas = role_areas
    elif areas and NEW_VACANCY.search(text):
        categories.append("vaga_nova")
    if "vaga_nova" not in categories:
        areas = []
    return categories, areas


def relevant_links(body: str) -> list[str]:
    found: list[str] = []
    action = re.compile(r"(preencher|respond(?:er|a)|iniciar|realizar|complete|fill out|take|start|schedule|agendar|marcar).{0,55}(question[aá]rio|assessment|teste|test|formul[aá]rio|interview|entrevista)|question[aá]rio obrigat[oó]rio|required assessment|pr[oó]xima etapa|next step|candidate portal|application portal|candidate-se|candidatar-se|apply now|inscreva-se na vaga", re.I)
    for match in re.finditer(r"https?://[^\s<>\"']+", body, re.I):
        url = match.group(0).rstrip(".,);]")
        context = body[max(0, match.start() - 220):match.start() + 80]
        if re.search(r"\.(?:png|jpe?g|gif|webp|svg)(?:\?|$)|unsubscribe|view.?online|tracking|track\.|pixel|open.gif", url, re.I):
            continue
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                 if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}]
        url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment))
        if action.search(context + " " + url) and url not in found:
            found.append(url)
    return found[:3]


def actionable_info(body: str) -> str:
    text = re.sub(r"https?://\S+", " ", body)
    text = re.sub(r"\s+", " ", text).strip()
    sentences = re.split(r"(?<=[.!?])\s+", text)
    signal = re.compile(r"question|assessment|teste|formul|entrevist|interview|pr[oó]xima etapa|next step|candidatura|application|selecionad|aprovad|rejeitad|reprovad|agendad|schedule|vaga|position", re.I)
    picked = [sentence.strip() for sentence in sentences if signal.search(sentence)]
    return " ".join(picked[:4])[:900]


SECRET_ENV_KEYS = {"EMAIL_PASSWORD", "DISCORD_WEBHOOK_URL"}


def dotenv_pairs(lines):
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise RuntimeError(f"Linha {line_number} inválida no arquivo .env; use CHAVE=valor.")
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise RuntimeError(f"Nome de variável inválido na linha {line_number} do .env.")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        yield key, value


def load_dotenv(env_path: Path | None = None) -> None:
    """Carrega apenas a configuração não sigilosa do .env."""
    env_path = env_path or Path(__file__).with_name(".env")
    lines = env_path.read_text(encoding="utf-8-sig").splitlines() if env_path.is_file() else []
    for key, value in dotenv_pairs(lines):
        if key not in SECRET_ENV_KEYS:
            os.environ.setdefault(key, value)


def protect_dotenv(base):
    path = base / ".env"
    if not path.is_file():
        return False
    original = path.read_bytes()
    lines = original.decode("utf-8-sig").splitlines(keepends=True)
    settings = {}
    for key, value in dotenv_pairs(lines):
        settings.setdefault(key, value)
    if not any(settings.get(key) for key in SECRET_ENV_KEYS):
        return False

    email = settings.get("EMAIL_USERNAME", "").strip()
    password = "".join(settings.get("EMAIL_PASSWORD", "").split())
    webhook = settings.get("DISCORD_WEBHOOK_URL", "")
    if not email:
        raise ValueError("Preencha EMAIL_USERNAME antes de migrar as credenciais.")
    if password and settings.get("EMAIL_IMAP_HOST", "").casefold() != "imap.gmail.com":
        raise ValueError("A migração de senha pelo Gerenciador de Credenciais está disponível para Gmail.")

    profile = conta.saved(base)
    if webhook and not conta.saved_webhook(base, email):
        conta.persist_webhook(base, email, webhook)
        if conta.saved_webhook(base, email) != webhook:
            raise RuntimeError("Não foi possível confirmar o webhook no Windows.")
    if password and profile is None:
        conta.persist(base, email, password)
        if conta.saved(base) != (email, password):
            raise RuntimeError("Não foi possível confirmar a credencial do Gmail no Windows.")

    safe_lines = [line for line in lines if line.partition("=")[0].strip() not in SECRET_ENV_KEYS]
    with NamedTemporaryFile(dir=base, delete=False) as staged:
        staged.write("".join(safe_lines).encode("utf-8"))
    replacement = Path(staged.name)
    try:
        if path.read_bytes() != original:
            raise RuntimeError("O .env foi alterado durante a migração. Execute o comando novamente.")
        replacement.replace(path)
    finally:
        replacement.unlink(missing_ok=True)
    return True


BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent


_profile = ContextVar("gmail_profile", default=None)
_discord_webhook = ContextVar("discord_webhook", default="")


def load_profile(base):
    load_dotenv(base / ".env")
    profile = conta.saved(base)
    _profile.set(profile)
    configured_email = os.getenv("EMAIL_USERNAME", "").strip()
    email = profile[0] if profile is not None else configured_email
    url = conta.saved_webhook(base, email) if email else ""
    if not url and email and email.casefold() == configured_email.casefold():
        url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    _discord_webhook.set(url)
    return email


def storage():
    profile = _profile.get()
    if not profile or profile[0].casefold() == os.getenv("EMAIL_USERNAME","").casefold():
        return BASE
    root = Path(os.environ["LOCALAPPDATA"]) / "MinhaVaga" / hashlib.sha256(profile[0].encode()).hexdigest()
    root.mkdir(parents=True, exist_ok=True)
    return root


def webhook_url():
    return _discord_webhook.get()


def outbox():
    db = sqlite3.connect(storage() / ".notificacoes.sqlite3", timeout=30)
    db.execute("CREATE TABLE IF NOT EXISTS avisos (chave TEXT PRIMARY KEY, dados TEXT, discord_id TEXT)")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pendentes_anteriores'").fetchone():
            db.execute("CREATE TABLE pendentes_anteriores AS SELECT chave FROM avisos WHERE dados IS NOT NULL")
    return db


def arrival_floor(mailbox, host, user, folder):
    # UIDs crescem dentro de cada pasta enquanto UIDVALIDITY permanecer igual.
    def number(field):
        values = mailbox.response(field)[1]
        if not values or not values[0] or not values[0].isdigit():
            raise RuntimeError(f"Servidor não informou {field}. Busca interrompida para proteger o histórico.")
        return int(values[0])

    validity, next_uid = number("UIDVALIDITY"), number("UIDNEXT")
    key = json.dumps([host.lower(), user.casefold(), folder, validity])
    with closing(outbox()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS marcos (pasta TEXT PRIMARY KEY, primeiro INTEGER NOT NULL)")
        db.execute("INSERT OR IGNORE INTO marcos VALUES (?, ?)", (key, next_uid))
        return db.execute("SELECT primeiro FROM marcos WHERE pasta=?", (key,)).fetchone()[0]


def remember(key, row):
    if webhook_url():
        with closing(outbox()) as db, db:
            db.execute("INSERT OR IGNORE INTO avisos(chave, dados) VALUES (?, ?)", (key, json.dumps(row)))


def discord_request(request):
    for attempt in range(5):
        try:
            return urlopen(request, timeout=25)
        except HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                error = RuntimeError(f"O Discord recusou a requisição (HTTP {exc.code}).")
                error.code = exc.code
                raise error from None
            delay = float(json.loads(exc.read()).get("retry_after", 2))
            if not 0 <= delay <= 60:
                raise RuntimeError("Discord solicitou uma pausa longa. Avisos pendentes foram preservados.")
            time.sleep(delay + 0.2)


def cleanup_discord_messages() -> None:
    webhook = webhook_url()
    if not webhook:
        return
    parts = urlsplit(webhook)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["with_components"] = "true"
    query["wait"] = "true"
    webhook = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    state_path = storage() / ".discord_messages.json"
    try:
        message_ids = json.loads(state_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        message_ids = []
    remaining_ids = []
    deleted = 0
    with closing(outbox()) as db:
        tracked = [row[0] for row in db.execute("SELECT discord_id FROM avisos WHERE discord_id IS NOT NULL")]
    for message_id in set(message_ids) | set(tracked):
        delete_url = webhook.split("?", 1)[0].rstrip("/") + f"/messages/{message_id}"
        if "thread_id" in query:
            delete_url += "?" + urlencode({"thread_id": query["thread_id"]})
        delete_request = Request(delete_url, headers={"User-Agent": "MinhaVaga/1.0"}, method="DELETE")
        try:
            with discord_request(delete_request):
                deleted += 1
        except Exception as exc:
            if getattr(exc, "code", None) == 404:
                deleted += 1
            else:
                remaining_ids.append(message_id)
                print(f"Aviso: não consegui apagar a mensagem Discord {message_id} (HTTP {getattr(exc, 'code', 'erro de conexão')}).", file=sys.stderr)
    with closing(outbox()) as db, db:
        db.executemany("UPDATE avisos SET discord_id=NULL WHERE discord_id=?", [(i,) for i in set(tracked)-set(remaining_ids)])
    state_path.write_text(json.dumps(remaining_ids), encoding="utf-8")
    print(f"Mensagens antigas do bot apagadas: {deleted}", flush=True)
    if deleted:
        removed_files = []
        for filename in ("resultados.txt", "resultados.json"):
            old_file = Path(__file__).with_name(filename)
            if old_file.is_file():
                old_file.unlink()
                removed_files.append(filename)
        if removed_files:
            print(f"Relatórios antigos removidos: {', '.join(removed_files)}", flush=True)


def send_discord(results: list[tuple[str, dict[str, Any]]]) -> None:
    webhook = webhook_url()
    if not webhook or not results:
        return
    parts = urlsplit(webhook)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["with_components"] = "true"
    query["wait"] = "true"
    webhook = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    for key, item in results:
        date_only = (item.get("data") or "").split("T", 1)[0] or "Data não informada"
        links = item.get("links", [])
        info = item.get("informacao", "").strip()[:900] or "Email relacionado à candidatura."
        if links:
            info += "\n\n**Links importantes**\n" + "\n".join(links)
        embed = {
            "title": (item.get("assunto") or "Atualização de candidatura")[:256],
            "description": info[:4000],
            "color": 5793266,
            "fields": [
                {"name": "Remetente", "value": (item.get("remetente") or "Não informado")[:1024], "inline": True},
                {"name": "Data", "value": date_only[:1024], "inline": True},
            ],
        }
        message_id = item.get("message_id", "").strip().strip("<>")
        components = []
        thread_id = str(item.get("thread_id", "")).strip()
        if message_id or thread_id.isdigit():
            account = quote(item.get("account") or "0", safe="@")
            if thread_id.isdigit():
                # Gmail web uses the hexadecimal form of its IMAP thread ID.
                gmail_url = f"https://mail.google.com/mail/u/{account}/#all/{int(thread_id):x}"
            else:
                gmail_url = f"https://mail.google.com/mail/u/{account}/#search/" + quote(f"rfc822msgid:{message_id}", safe="")
            components = [{"type": 1, "components": [{"type": 2, "style": 5, "label": "Abrir email no Gmail", "url": gmail_url}]}]
        payload = json.dumps({"embeds": [embed], "components": components, "allowed_mentions": {"parse": []}}).encode("utf-8")
        request = Request(webhook, data=payload, headers={"Content-Type": "application/json", "User-Agent": "MinhaVaga/1.0"}, method="POST")
        with discord_request(request) as response:
            returned = json.load(response)
        if not returned.get("id"):
            raise RuntimeError("Discord não confirmou o envio.")
        with closing(outbox()) as db, db:
            db.execute("UPDATE avisos SET dados=NULL, discord_id=? WHERE chave=?", (returned["id"], key))



def period_start(days, today=None):
    if days < 1:
        raise ValueError("O período precisa ter pelo menos um dia.")
    start = (today or date.today()) - timedelta(days=days - 1)
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return f"{start.day:02}-{months[start.month - 1]}-{start.year}"


def scan(days: int | None, limit: int, folder: str, mark_read: bool = False, unread_only: bool = False, review: bool = False, progress=None, on_match=None, initialize_only=False) -> tuple[list[dict[str, Any]], int]:
    host = os.getenv("EMAIL_IMAP_HOST", "").strip()
    username = os.getenv("EMAIL_USERNAME", "").strip()
    password = os.getenv("EMAIL_PASSWORD", "")
    port = int(os.getenv("EMAIL_IMAP_PORT", "993"))
    profile = _profile.get()
    if profile is not None:
        username, password = profile
        host, port = "imap.gmail.com", 993
    if not host or not username or not password:
        raise RuntimeError("Configure EMAIL_IMAP_HOST, EMAIL_USERNAME e EMAIL_PASSWORD. Consulte README.md.")

    results: list[dict[str, Any]] = []
    scanned = 0
    since = period_start(days) if days is not None else None
    historical = review and days is not None
    if historical and mark_read:
        raise ValueError("A revisão por período usa somente leitura.")
    state_path = storage() / ".processed_emails.json"
    try:
        processed = set() if review else set(json.loads(state_path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        processed = set()
    processed_now = set(processed)
    with imaplib.IMAP4_SSL(host, port, timeout=30, ssl_context=ssl.create_default_context()) as mailbox:
        gmail = host.casefold() == "imap.gmail.com"
        if gmail:
            password = "".join(password.split())
        try:
            mailbox.login(username, password)
        except imaplib.IMAP4.error as exc:
            refusal = str(exc).casefold()
            if gmail and any(reason in refusal for reason in ("authenticationfailed", "invalid credentials", "application-specific password")):
                raise RuntimeError(
                    "O Gmail recusou o login. Em Gerenciar conta, escolha Trocar conta "
                    "e conecte o mesmo endereço com uma nova senha de aplicativo do Google."
                ) from None
            raise
        if folder.lower() == "all":
            status, boxes = mailbox.list()
            if status != "OK":
                raise RuntimeError("Não foi possível listar as pastas IMAP.")
            folders = []
            for entry in boxes or []:
                if not entry:
                    continue
                decoded = entry.decode("utf-8", errors="replace")
                match = re.search(r'"((?:[^"\\]|\\.)*)"\s*$', decoded)
                name = match.group(1).replace('\\"', '"') if match else decoded.rsplit(" ", 1)[-1].strip('"')
                flags = decoded.partition(")")[0].lower().split("(")[-1].split()
                if r"\all" in flags:
                    folders = [name]
                    break
                if r"\noselect" in flags:
                    continue
                if not re.search(r"spam|lixeira|trash|deleted|junk", name, re.I):
                    folders.append(name)
        else:
            folders = [folder]
        for folder_name in folders:
            if progress:
                progress(folder_name)
            quoted_folder = '"' + folder_name.replace("\\", "\\\\").replace('"', '\\"') + '"'
            status, _ = mailbox.select(quoted_folder, readonly=initialize_only or not mark_read)
            if status != "OK":
                continue
            if historical:
                criteria = ("UNSEEN", "SINCE", since) if unread_only else ("SINCE", since)
                status, data = mailbox.uid("search", None, *criteria)
            elif unread_only:
                first = arrival_floor(mailbox, host, username, folder_name)
                if initialize_only:
                    continue
                status, data = mailbox.uid("search", None, "UNSEEN", "UID", f"{first}:4294967295")
            else:
                status, data = mailbox.uid("search", None, "SINCE", since)
            if status != "OK":
                continue
            uids = data[0].split() if data and data[0] else []
            selected = uids[-limit:] if limit else uids
            if review:
                selected = list(reversed(selected))
            supports_threads = b"X-GM-EXT-1" in mailbox.capabilities
            attrs = "(X-GM-THRID BODY.PEEK[])" if supports_threads else "(BODY.PEEK[])"
            for index, uid in enumerate(selected, 1):
                if progress:
                    progress(f"{folder_name} · {index}/{len(selected)}")
                folder_uid_key = f"{folder_name}|{uid.decode('ascii', errors='replace')}"
                if folder_uid_key in processed and not review:
                    if mark_read:
                        mailbox.uid("store", uid, "+FLAGS.SILENT", "(\\Seen)")
                    continue
                safe_print(f"Lendo email {scanned + 1} na pasta {folder_name} (UID {uid.decode('ascii', errors='replace')})...", flush=True)
                status, fetched = mailbox.uid("fetch", uid, attrs)
                if status != "OK" or not fetched:
                    continue
                raw = next((item[1] for item in fetched if isinstance(item, tuple) and len(item) > 1 and isinstance(item[1], bytes)), None)
                if raw is None:
                    continue
                metadata = b" ".join(item[0] for item in fetched if isinstance(item, tuple) and isinstance(item[0], bytes))
                thread_match = re.search(rb"X-GM-THRID\s+(\d+)", metadata, re.I)
                gmail_thread_id = thread_match.group(1).decode("ascii") if thread_match else ""
                message = email.message_from_bytes(raw)
                message_id = message.get("Message-ID", "").strip().strip("<>").lower()
                stable_key = f"message-id:{message_id}" if message_id else "sha256:" + hashlib.sha256(raw).hexdigest()
                already_seen = stable_key in processed or stable_key in processed_now
                processed_now.add(folder_uid_key)
                processed_now.add(stable_key)
                if already_seen:
                    if mark_read:
                        mailbox.uid("store", uid, "+FLAGS.SILENT", "(\\Seen)")
                    continue
                scanned += 1
                subject = decode_header_value(message.get("Subject"))
                safe_print(f"  Assunto: {subject or '(sem assunto)'}", flush=True)
                body = get_body(message)
                sender = decode_header_value(message.get("From"))
                categories, areas = classify(subject, body, sender)
                if categories:
                    try:
                        mail_date = parsedate_to_datetime(message.get("Date", "")).isoformat()
                    except (TypeError, ValueError, OverflowError):
                        mail_date = message.get("Date", "")
                    results.append({"account": username, "data": mail_date, "remetente": sender, "assunto": subject, "tipo": ", ".join(categories), "areas": areas, "informacao": actionable_info(body), "links": relevant_links(body), "message_id": message.get("Message-ID", ""), "thread_id": gmail_thread_id, "uid": uid.decode("ascii", errors="replace")})
                    if not historical:
                        remember(username.casefold() + "|" + stable_key, results[-1])
                if mark_read:
                    status, _ = mailbox.uid("store", uid, "+FLAGS.SILENT", "(\\Seen)")
                    if status != "OK":
                        raise RuntimeError("O servidor não confirmou a marcação como lido.")
                if categories and on_match:
                    on_match(results[-1])
    if not review:
        state_path.write_text(json.dumps(sorted(processed_now), ensure_ascii=False), encoding="utf-8")
    return results, scanned


def main() -> int:
    parser = argparse.ArgumentParser(description="Filtra emails de entrevistas, candidaturas, questionários e vagas de tecnologia/administrativo.")
    parser.add_argument("--dias", type=int, default=30, help="Buscar os últimos N dias (padrão: 30).")
    parser.add_argument("--limite", type=int, default=500, help="Máximo de emails recentes a analisar; 0 = sem limite.")
    parser.add_argument("--pasta", default="ALL", help="ALL busca todas as pastas (exceto spam/lixeira); também aceita o nome de uma pasta.")
    parser.add_argument("--saida", default="resultados.txt", help="Relatório de texto legível.")
    parser.add_argument("--csv", help="Também salvar uma cópia em CSV neste caminho.")
    parser.add_argument("--marcar-como-lido", action="store_true", help="Marca como lidos os emails processados.")
    parser.add_argument("--nao-lidos", action="store_true", help="Busca somente emails não lidos (usar na automação de logon).")
    config = parser.add_mutually_exclusive_group()
    config.add_argument("--proteger-credenciais", action="store_true", help="Move os segredos do .env para o Windows.")
    config.add_argument("--configurar-discord", action="store_true", help="Guarda o webhook do Discord no Windows.")
    args = parser.parse_args()
    if args.dias < 1 or args.limite < 0:
        parser.error("--dias precisa ser maior que zero e --limite não pode ser negativo.")
    try:
        if args.proteger_credenciais:
            migrated = protect_dotenv(BASE)
            safe_print("Credenciais migradas." if migrated else "Nenhuma credencial no .env.")
            return 0
        if args.configurar_discord:
            address = load_profile(BASE)
            if not address:
                raise RuntimeError("Conecte seu Gmail pelo dashboard antes de configurar o Discord.")
            if not sys.stdin.isatty():
                raise RuntimeError("Abra um terminal interativo para informar o webhook.")
            conta.persist_webhook(BASE, address, getpass.getpass("Webhook do Discord: ").strip())
            safe_print("Webhook salvo no Gerenciador de Credenciais do Windows.")
            return 0
        if not load_profile(BASE):
            raise RuntimeError("Conecte sua conta no dashboard para usar a automação.")
        results, scanned = scan(args.dias, args.limite, args.pasta, mark_read=args.marcar_como_lido, unread_only=args.nao_lidos)
        cleanup_discord_messages()
        with closing(outbox()) as db:
            pending = [(k,json.loads(v)) for k,v in db.execute("SELECT chave,dados FROM avisos WHERE dados IS NOT NULL AND chave NOT IN (SELECT chave FROM pendentes_anteriores) ORDER BY rowid")]
        if pending and webhook_url():
            results = [item for _,item in pending]
        send_discord(pending)
    except (RuntimeError, imaplib.IMAP4.error, OSError, ValueError) as exc:
        safe_print(f"Erro: {exc}", file=sys.stderr)
        return 1

    output = Path(args.saida).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Remove saídas das versões anteriores para manter apenas o relatório atual.
    for old_name in ("resultados.json", "resultados.txt", "resultados.csv"):
        old_result = Path(__file__).with_name(old_name)
        if old_result != output and old_result.exists():
            old_result.unlink()
    lines = ["RESULTADOS DE EMAILS — MINHA VAGA", "=" * 34, f"Emails analisados: {scanned}", f"Resultados encontrados: {len(results)}", ""]
    for index, row in enumerate(results, start=1):
        lines.extend([f"{index}. {row['tipo'].replace('_', ' ').title()}", f"   Assunto: {row['assunto']}", f"   Remetente: {row['remetente']}", f"   Data: {row['data'].split('T', 1)[0]}", f"   Área: {', '.join(row['areas']) or 'qualquer área (candidatura em andamento)'}", f"   Informação: {row['informacao']}", f"   Links: {' | '.join(row['links'])}", ""])
    if not results:
        lines.append("Nenhum email relevante encontrado.")
    output.write_text("\n".join(lines), encoding="utf-8")
    if args.csv:
        csv_path = Path(args.csv).expanduser()
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=["data", "remetente", "assunto", "tipo", "areas", "informacao", "links", "uid"])
            writer.writeheader()
            for row in results:
                writer.writerow({"data": row["data"], "remetente": row["remetente"], "assunto": row["assunto"], "tipo": row["tipo"], "areas": ", ".join(row["areas"]), "informacao": row["informacao"], "links": " | ".join(row["links"]), "uid": row["uid"]})

    safe_print(f"Emails analisados: {scanned}")
    safe_print(f"Emails relevantes: {len(results)}")
    for row in results:
        safe_print(f"- {row['tipo'].replace('_', ' ').title()} | {', '.join(row['areas'])} | {row['assunto']} — {row['remetente']}")
    print(f"Resultado salvo em: {output.resolve()}")
    if args.csv:
        print(f"CSV salvo em: {Path(args.csv).expanduser().resolve()}")
    return 0


if __name__ == "__main__":
    import msvcrt
    with (BASE / ".automacao.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            print("Já existe uma automação em andamento.")
            raise SystemExit(0)
        raise SystemExit(main())
