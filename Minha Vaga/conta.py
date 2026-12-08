"""Conta IMAP do usuário atual, armazenada no Gerenciador de Credenciais do Windows."""
import hashlib
import imaplib
import ssl
import re


def target(base):
    return "MinhaVaga/Gmail/" + hashlib.sha256(str(base.resolve()).casefold().encode()).hexdigest()[:24]


def read_credential(name):
    if __import__("sys").platform != "win32":
        return None
    import win32cred
    import pywintypes
    try:
        cred = win32cred.CredRead(name, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as exc:
        if exc.winerror == 1168:
            return None
        raise RuntimeError("Não foi possível abrir a credencial no Windows.") from None
    return (cred["UserName"], cred["CredentialBlob"].decode("utf-16-le"))


def write_credential(name, username, secret):
    import win32cred
    import pywintypes
    try:
        win32cred.CredWrite(dict(Type=win32cred.CRED_TYPE_GENERIC, TargetName=name,
                                 UserName=username, CredentialBlob=secret,
                                 Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)
    except pywintypes.error:
        raise RuntimeError("Não foi possível salvar a credencial no Windows.") from None


def saved(base):
    credential = read_credential(target(base))
    return ("", "") if credential and credential[0] == "desconectado" else credential


def persist(base, email, password):
    write_credential(target(base), email, password)


def discord_target(base, email):
    account = hashlib.sha256(email.casefold().encode()).hexdigest()
    return target(base).replace("/Gmail/", "/Discord/") + "/" + account


def saved_webhook(base, email):
    credential = read_credential(discord_target(base, email))
    return credential[1] if credential else ""


def persist_webhook(base, email, url):
    if not re.fullmatch(
        r"https://(?:(?:canary|ptb)\.)?(?:discord\.com|discordapp\.com)/api/(?:v\d+/)?"
        r"webhooks/\d+/[A-Za-z0-9_-]+(?:\?thread_id=\d+)?", url
    ):
        raise ValueError("Informe uma URL de webhook válida do Discord.")
    write_credential(discord_target(base, email), email, url)


def connect(base, email, password):
    email=email.strip().lower()
    password=password.replace(" ", "")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or not re.fullmatch(r"[A-Za-z0-9]{16}",password):
        raise ValueError("Informe o endereço de e-mail e a senha de aplicativo de 16 caracteres.")
    try:
        with imaplib.IMAP4_SSL("imap.gmail.com",993,ssl_context=ssl.create_default_context(),timeout=20) as mailbox:
            mailbox.login(email,password)
            if mailbox.select("INBOX",readonly=True)[0] != "OK":
                raise ValueError("O Gmail não permitiu a leitura da caixa de entrada.")
    except imaplib.IMAP4.error:
        raise ValueError("O Gmail recusou o acesso. Confira o e-mail e a senha de aplicativo.") from None
    persist(base,email,password)
    return email

