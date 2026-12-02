import unittest

from minha_vaga import classify


class ExemplosDeRecrutamento(unittest.TestCase):
    def test_exemplos_e_controles(self):
        casos = [
            ("Processo Seletivo - FPF", "Você participou do processo seletivo para a vaga de Estagiário de Análise de Dados. Não vamos dar continuidade com a sua candidatura.", (["avanco_candidatura"], [])),
            ("Amazon abriu vaga Informática / TI", "Abriu uma oportunidade na área Informática / TI. Quero esta vaga.", (["vaga_nova"], ["tecnologia"])),
            ("Contato da recrutadora", "Faço parte do RH do Grupo. Temos oportunidades para o cargo de Atendente de Loja. Salário e horários disponíveis.", (["vaga_nova"], [])),
            ("Auxiliar de Escritório na empresa Exemplo", "Com base no seu currículo, você seria uma ótima opção para a vaga de Auxiliar de Escritório. Envie uma candidatura rápida.", (["vaga_nova"], ["administrativo"])),
            ("Atendente de Loja", "Temos oportunidades para o cargo de Atendente de Loja. Ver vaga.", ([], [])),
            ("Seu perfil profissional", "Confira a vaga de Auxiliar de Escritório. Ver vaga.", ([], [])),
            ("Inscrição recebida", "Recebemos sua candidatura à vaga de Auxiliar de Escritório.", ([], [])),
        ]
        for assunto, corpo, esperado in casos:
            with self.subTest(assunto=assunto):
                self.assertEqual(classify(assunto, corpo), esperado)
