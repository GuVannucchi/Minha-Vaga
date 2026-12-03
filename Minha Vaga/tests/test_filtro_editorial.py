import unittest
from email.message import EmailMessage

from minha_vaga import actionable_info, classify, get_body, relevant_links


class FiltroEditorialETemplates(unittest.TestCase):
    def test_noticia_com_palavras_de_recrutamento(self):
        body = "A vaga de Barroso está aberta. Você foi selecionado entre 2192 leitores."
        for sender in ("the news <newsletter@thenewscc.com.br>", "Notícias <boletim@exemplo.com>"):
            with self.subTest(sender=sender):
                self.assertEqual(classify("O que está por trás da queda do PIB?", body, sender), ([], []))

    def test_rh_e_alerta_real_de_emprego(self):
        self.assertEqual(classify("Entrevista agendada", "Sua candidatura avançou.",
                                  "RH <rh@empresa.example>")[0], ["avanco_candidatura"])
        self.assertEqual(classify("Nova vaga de tecnologia", "Vaga aberta para leitores.",
                                  "Oportunidades <newsletter@empregos.example>")[0], ["vaga_nova"])

    def test_resumo_sem_estilos_e_imagens(self):
        copy = "Amazon - Vaga em Tecnologia da Informação"
        msg = EmailMessage()
        msg.set_content(copy + " body, table, td, a { font-family: Arial; } "
                        "img { height: 20px; width: 40px; } "
                        "@media only screen and (max-width: 620px) { .wrapper { width:100%; } } "
                        "![banner](https://exemplo.com/banner.png) "
                        "Responda ao questionário. https://exemplo.com/form")
        text = get_body(msg)
        self.assertIn(copy, text)
        self.assertEqual(relevant_links(text), ["https://exemplo.com/form"])
        self.assertEqual(actionable_info(text), copy + " Responda ao questionário.")

    def test_html_inclusive_quando_rotulado_como_texto(self):
        for subtype in ("plain", "html"):
            with self.subTest(subtype=subtype):
                msg = EmailMessage()
                msg.set_content('<style>img { width:100%; }</style><p>Entrevista amanhã.</p>'
                                '<img width="240" src="cid:img">', subtype=subtype)
                self.assertEqual(get_body(msg), "Entrevista amanhã.")
