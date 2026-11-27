from __future__ import annotations

from receiptor import extract_receipt_metadata


def test_extract_receipt_metadata_standard_header() -> None:
    text = (
        "Antonelli Supermercado Ltda\n"
        "CNPJ: 07.732.866/0001-36\n"
        "Rua Soldado Constitucionalista , 54 , , Jardim Soares , Itapira , SP\n"
        "ARROZ (Código: 1 ) Vl. Total\n"
        "Qtde.:1 UN: UN Vl. Unit.: 10,00\n"
        "Número: 123 Série: 1 Emissão: 07/11/2026 18:46:25 - Via Consumidor\n"
    )

    meta = extract_receipt_metadata(text)

    assert meta == {
        "issue_date": "2026-11-07",
        "issue_month": "2026-11",
        "store_name": "Antonelli Supermercado Ltda",
        "cnpj": "07.732.866/0001-36",
        "city": "Itapira",
        "state": "SP",
    }


def test_extract_receipt_metadata_wrapped_state_and_print_header() -> None:
    text = (
        "Consulta Resumida NFC-e - Secretaria da Fazenda... https://www.nfce.fazenda.sp.gov.br/NFCeConsultaPublica/Paginas/Cons...\n"
        "SUPERMERCADO JARDIM PARAISO LTDA\n"
        "CNPJ: 43.248.513/0001-29\n"
        "AV BRASIL, 2952, PQ DA FELICIDADE , 2952 , , PQ FELICIDADE , ITAPIRA\n"
        ", SP\n"
        "CAFE (Código: 2 ) Vl. Total\n"
        "Qtde.:1 UN: UN Vl. Unit.: 15,00\n"
        "Número: 10556 Série: 4 Emissão: 03/03/2026 11:46:00 - Via Consumidor\n"
    )

    meta = extract_receipt_metadata(text)

    assert meta == {
        "issue_date": "2026-03-03",
        "issue_month": "2026-03",
        "store_name": "SUPERMERCADO JARDIM PARAISO LTDA",
        "cnpj": "43.248.513/0001-29",
        "city": "ITAPIRA",
        "state": "SP",
    }


def test_extract_receipt_metadata_wrapped_two_line_address_with_documento_header() -> None:
    text = (
        "DOCUMENTO AUXILIAR DA NOTA FISCAL DE CONSUMIDOR... https://www.nfce.fazenda.sp.gov.br/...\n"
        "COVABRA SUPERMERCADOS LTDA\n"
        "CNPJ: 61.233.151/0033-61\n"
        "AV MARIA THEREZA SILVEIRA DE BARROS CAMARGO , 1525 , , JARDIM\n"
        "AQUARIUS , LIMEIRA , SP\n"
        "LEITE (Código: 3 ) Vl. Total\n"
        "Emissão: 21/11/2026 10:00:00 - Via Consumidor\n"
    )

    meta = extract_receipt_metadata(text)

    assert meta == {
        "issue_date": "2026-11-21",
        "issue_month": "2026-11",
        "store_name": "COVABRA SUPERMERCADOS LTDA",
        "cnpj": "61.233.151/0033-61",
        "city": "LIMEIRA",
        "state": "SP",
    }


def test_extract_receipt_metadata_missing_fields() -> None:
    meta = extract_receipt_metadata("plain text without receipt metadata")

    assert meta == {
        "issue_date": "",
        "issue_month": "",
        "store_name": "",
        "cnpj": "",
        "city": "",
        "state": "",
    }
