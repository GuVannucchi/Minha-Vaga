import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import conta
import minha_vaga as agent


class CredenciaisTest(unittest.TestCase):
    def test_migracao_preserva_conta_salva_e_remove_segredos_do_arquivo(self):
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            env = base / ".env"
            env.write_text("EMAIL_IMAP_HOST=imap.gmail.com\nEMAIL_USERNAME=teste@example.org\n"
                           "EMAIL_PASSWORD=abcd efgh ijkl mnop\nDISCORD_WEBHOOK_URL=segredo-ficticio\n",
                           encoding="utf-8")
            with patch.object(conta, "saved", return_value=("teste@example.org", "senha-salva")), \
                    patch.object(conta, "persist") as save_gmail, \
                    patch.object(conta, "saved_webhook", side_effect=["", "segredo-ficticio"]), \
                    patch.object(conta, "persist_webhook") as save_discord:
                self.assertTrue(agent.protect_dotenv(base))
                self.assertFalse(agent.protect_dotenv(base))
                save_gmail.assert_not_called()
                save_discord.assert_called_once_with(base, "teste@example.org", "segredo-ficticio")
            self.assertEqual(env.read_text(encoding="utf-8"),
                             "EMAIL_IMAP_HOST=imap.gmail.com\nEMAIL_USERNAME=teste@example.org\n")

    def test_edicao_de_env_aguarda_confirmacao_do_cofre(self):
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            env = base / ".env"
            original = b"EMAIL_USERNAME=teste@example.org\nDISCORD_WEBHOOK_URL=segredo-ficticio\n"
            env.write_bytes(original)
            with patch.object(conta, "saved", return_value=None), \
                    patch.object(conta, "saved_webhook", return_value=""), \
                    patch.object(conta, "persist_webhook"):
                with self.assertRaisesRegex(RuntimeError, "confirmar"):
                    agent.protect_dotenv(base)
            self.assertEqual(env.read_bytes(), original)

    def test_webhook_e_carregado_para_conta_ativa(self):
        with patch.dict(os.environ, {"EMAIL_USERNAME": "conta-antiga@example.org",
                                     "DISCORD_WEBHOOK_URL": "webhook-de-outra-conta"}, clear=True), \
                patch.object(agent, "load_dotenv"), \
                patch.object(conta, "saved", return_value=("atual@example.org", "senha")), \
                patch.object(conta, "saved_webhook", return_value="") as read_webhook:
            try:
                self.assertEqual(agent.load_profile(agent.BASE), "atual@example.org")
                self.assertEqual(agent.webhook_url(), "")
                read_webhook.assert_called_once_with(agent.BASE, "atual@example.org")
            finally:
                agent._profile.set(None)
                agent._discord_webhook.set("")
