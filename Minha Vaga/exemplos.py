"""Caixa fictícia para experimentar o painel sem serviços externos."""
from datetime import date, timedelta
from minha_vaga import classify

EXAMPLES = (
    (0, False, "Convite para entrevista", "Próxima etapa da sua candidatura."),
    (0, True, "Questionário da candidatura", "Responda ao teste online."),
    (2, False, "Nova vaga de software", "Estamos contratando desenvolvedor."),
    (6, True, "Nova vaga administrativa", "Vaga aberta para assistente administrativo."),
    (9, True, "Teste técnico da vaga", "Questionário para a próxima etapa."),
    (14, False, "Questionário do processo seletivo", "Realize a avaliação técnica."),
    (0, False, "Cupom da semana", "Desconto na próxima compra."),
)

def demo_scan(days, include_read):
    rows = []
    scanned = 0
    for age, read, subject, body in EXAMPLES:
        if age >= days or (read and not include_read):
            continue
        scanned += 1
        kinds, areas = classify(subject, body)
        if kinds:
            rows.append(dict(assunto=subject, remetente="Equipe de seleção <teste@example.org>",
                             data=(date.today()-timedelta(days=age)).isoformat(), tipo=", ".join(kinds),
                             areas=areas, informacao=body, thread_id="", message_id=""))
    return rows, scanned
