"""Conta IMAP do usuário atual, armazenada no Gerenciador de Credenciais do Windows."""
import hashlib
import imaplib
import ssl
import re


def target(base):
    return "MinhaVaga/Gmail/" + hashlib.sha256(str(base.resolve()).casefold().encode()).hexdigest()[:24]


def saved(base):
    if __import__("sys").platform != "win32":
        return None
    import win32cred
    import pywintypes
    try:
        cred = win32cred.CredRead(target(base), win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as exc:
        if exc.winerror == 1168:
            return None
        raise RuntimeError("Não foi possível abrir a credencial no Windows.") from None
    if cred["UserName"] == "desconectado":
        return ("","")
    return (cred["UserName"], cred["CredentialBlob"].decode("utf-16-le"))


def persist(base, email, password):
    import win32cred
    win32cred.CredWrite(dict(Type=win32cred.CRED_TYPE_GENERIC, TargetName=target(base),
                             UserName=email, CredentialBlob=password,
                             Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)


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

