"""Prepara a DFP consolidada de 2025 da WEG para a carga manual do MVP 1.

Lê somente um ZIP local da CVM; não consulta fontes externas nem grava no banco.
"""

import argparse
import csv
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from zipfile import ZipFile


CNPJ = "84.429.695/0001-11"
REFERENCE_DATE = "2025-12-31"
SOURCE_URL = (
    "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/"
    "dfp_cia_aberta_2025.zip"
)
STATEMENTS = ("DRE", "BPA", "BPP", "DFC_MI")
HEADER = (
    "ticker", "market", "company_name", "sector", "currency",
    "period_start", "period_end", "statement_type", "scope",
    "published_at", "revision", "source_uri", "account_code",
    "account_name", "amount", "unit",
)


def read_csv(archive: ZipFile, member: str) -> list[dict[str, str]]:
    content = archive.read(member).decode("iso-8859-1")
    return list(csv.DictReader(StringIO(content), delimiter=";"))


def field(value: str) -> str:
    if not value or any(character in value for character in "\t\r\n"):
        raise ValueError(f"Campo vazio ou incompatível com TSV: {value!r}")
    return value


def prepare(archive_path: Path, output_dir: Path) -> dict:
    archive_bytes = archive_path.read_bytes()
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "source_uri": SOURCE_URL,
        "archive_sha256": sha256(archive_bytes).hexdigest(),
        "cnpj": CNPJ,
        "reference_date": REFERENCE_DATE,
        "statements": {},
    }
    with ZipFile(archive_path) as archive:
        metadata = [row for row in read_csv(archive, "dfp_cia_aberta_2025.csv")
                    if row["CNPJ_CIA"] == CNPJ and row["DT_REFER"] == REFERENCE_DATE]
        if not metadata:
            raise ValueError("DFP da WEG de 2025 não encontrada no ZIP")
        revision = max(int(row["VERSAO"]) for row in metadata)
        document = next(row for row in metadata if int(row["VERSAO"]) == revision)
        manifest["document_id"] = document["ID_DOC"]
        manifest["revision"] = revision
        manifest["received_at"] = document["DT_RECEB"]

        for statement in STATEMENTS:
            member = f"dfp_cia_aberta_{statement}_con_2025.csv"
            source_rows = [row for row in read_csv(archive, member)
                           if row["CNPJ_CIA"] == CNPJ
                           and row["DT_REFER"] == REFERENCE_DATE
                           and int(row["VERSAO"]) == revision
                           and row["ORDEM_EXERC"] == "ÚLTIMO"
                           and row["DT_FIM_EXERC"] == REFERENCE_DATE]
            if not source_rows:
                raise ValueError(f"Sem contas atuais em {member}")
            account_codes: set[str] = set()
            lines = ["\t".join(HEADER)]
            for row in source_rows:
                if row["MOEDA"] != "REAL" or row["ESCALA_MOEDA"] != "MIL":
                    raise ValueError(f"Moeda ou escala inesperada em {member}")
                if "DT_INI_EXERC" in row and row["DT_INI_EXERC"] != "2025-01-01":
                    raise ValueError(f"Período anual inesperado em {member}")
                code = field(row["CD_CONTA"])
                if code in account_codes:
                    raise ValueError(f"Conta duplicada em {member}: {code}")
                account_codes.add(code)
                amount = field(row["VL_CONTA"])
                try:
                    if not Decimal(amount).is_finite():
                        raise ValueError(f"Valor decimal não finito em {member}: {amount}")
                except InvalidOperation as error:
                    raise ValueError(f"Valor decimal inválido em {member}: {amount}") from error
                period_start = "2025-01-01" if "DT_INI_EXERC" in row else REFERENCE_DATE
                values = (
                    "WEGE3", "B3", field(document["DENOM_CIA"]), "Industrial", "BRL",
                    period_start, REFERENCE_DATE, statement, "consolidated",
                    field(document["DT_RECEB"]), str(revision), SOURCE_URL,
                    code, field(row["DS_CONTA"]), amount, "BRL_THOUSANDS",
                )
                lines.append("\t".join(values))
            filename = f"wege3_dfp_2025_{statement.lower()}_con.tsv"
            output = output_dir / filename
            output.write_text("\n".join(lines) + "\n", encoding="utf-8")
            manifest["statements"][statement] = {
                "archive_member": member,
                "file": filename,
                "accounts": len(source_rows),
                "sha256": sha256(output.read_bytes()).hexdigest(),
            }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="ZIP dfp_cia_aberta_2025.zip da CVM")
    parser.add_argument("output_dir", type=Path, help="Diretório para os TSVs")
    args = parser.parse_args()
    manifest = prepare(args.archive, args.output_dir)
    print(f"DFP {manifest['document_id']} revisão {manifest['revision']}")
    for name, details in manifest["statements"].items():
        print(f"{name}: {details['accounts']} contas -> {details['file']}")


if __name__ == "__main__":
    main()
