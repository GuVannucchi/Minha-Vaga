import io
import os
import sys
import unittest
from pathlib import Path

# Os módulos do app ficam na pasta acima de tests/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from datetime import date
from email.message import EmailMessage
from unittest.mock import MagicMock, patch
from exemplos import demo_scan
import minha_vaga as agent


class BuscaTest(unittest.TestCase):
    def test_periodos_inclusivos(self):
        today = date(2026, 3, 1)
        self.assertEqual([agent.period_start(n, today) for n in (1, 7, 15)],
                         ["01-Mar-2026", "23-Feb-2026", "15-Feb-2026"])

    def test_demonstracao(self):
        for days, unread, all_mail in [(1, 1, 2), (7, 2, 4), (15, 3, 6)]:
            for include, expected in [(False, unread), (True, all_mail)]:
                with self.subTest(days=days, include=include):
                    rows, scanned = demo_scan(days, include)
                    self.assertEqual(len(rows), expected)
                    self.assertEqual(scanned, expected + 1)

    def test_gmail_recusa_senha_de_aplicativo(self):
        config = {"EMAIL_IMAP_HOST": "imap.gmail.com", "EMAIL_USERNAME": "teste@example.org",
                  "EMAIL_PASSWORD": "abcd efgh ijkl mnop"}
        with patch.dict(os.environ, config), patch.object(agent.imaplib, "IMAP4_SSL") as server:
            box = server.return_value.__enter__.return_value
            box.login.side_effect = agent.imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")
            with self.assertRaisesRegex(RuntimeError, "senha de aplicativo"):
                agent.scan(1, 0, "INBOX", review=True)
            box.login.assert_called_once_with("teste@example.org", "abcdefghijklmnop")
            box.select.assert_not_called()

    def test_busca_manual_imap(self):
        msg = EmailMessage()
        msg["Subject"] = "Questionário da candidatura"
        msg.set_content("Responda ao teste online.")
        for days in (1,7,15):
            for unread in (True,False):
                with self.subTest(days=days, unread=unread), patch.dict(os.environ, {
                        "EMAIL_IMAP_HOST":"example.org","EMAIL_USERNAME":"teste","EMAIL_PASSWORD":"teste"}), \
                        patch.object(agent.imaplib,"IMAP4_SSL") as server, \
                        patch.object(agent,"remember") as queue, patch.object(agent,"arrival_floor") as floor:
                    box = server.return_value.__enter__.return_value
                    box.select.return_value = ("OK", [])
                    box.uid.side_effect = [("OK",[b"10"]),("OK",[(b"10", msg.as_bytes())])]
                    rows, count = agent.scan(days,0,"INBOX",review=True,unread_only=unread)
                    criteria = ("UNSEEN",) if unread else ()
                    self.assertEqual(box.uid.call_args_list[0].args,
                                     ("search",None,*criteria,"SINCE",agent.period_start(days)))
                    box.select.assert_called_once_with('"INBOX"',readonly=True)
                    self.assertEqual([c.args[0] for c in box.uid.call_args_list],["search","fetch"])
                    self.assertEqual((count,len(rows)),(1,1))
                    queue.assert_not_called()
                    floor.assert_not_called()

    def test_bridge_demo_e_url(self):
        import dashboard
        bridge = dashboard.Bridge("Branco")
        snap = bridge.run_demo(15, True)
        self.assertEqual((snap["scanned"], len(snap["rows"])), (7, 6))
        self.assertTrue(snap["searched"])
        self.assertFalse(bridge.open_url("javascript:alert(1)"))
        with patch.object(dashboard.webbrowser, "open", return_value=True) as opener:
            self.assertTrue(bridge.open_url("https://mail.google.com/mail/u/0/#all/1"))
            opener.assert_called_once()

    def test_assunto_com_emoji_em_stdout_cp1252(self):
        msg = EmailMessage()
        msg["Subject"] = "\U0001f464 Convite para entrevista"
        msg.set_content("Avançou para a próxima etapa.")
        buf = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict")
        with patch.dict(os.environ, {"EMAIL_IMAP_HOST": "example.org", "EMAIL_USERNAME": "teste", "EMAIL_PASSWORD": "teste"}), \
                patch.object(agent.imaplib, "IMAP4_SSL") as server, \
                patch("sys.stdout", buf):
            box = server.return_value.__enter__.return_value
            box.select.return_value = ("OK", [])
            box.uid.side_effect = [("OK", [b"11"]), ("OK", [(b"11", msg.as_bytes())])]
            rows, count = agent.scan(1, 0, "INBOX", review=True, unread_only=True)
        self.assertEqual((count, len(rows)), (1, 1))
        self.assertIn("Convite para entrevista", rows[0]["assunto"])


if __name__ == "__main__":
    unittest.main()
