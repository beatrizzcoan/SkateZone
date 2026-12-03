"""Garante que o template.yaml (SAM) e as pastas das Lambdas continuam coerentes."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "template.yaml").read_text(encoding="utf-8")

# Lambdas que existem no repositório mas não estão ligadas a nenhuma rota/função do template.
# Se religar alguma, remova-a daqui (o teste avisa).
ORPHANS = set()


def declared_dirs():
    return set(re.findall(r"CodeUri:\s*([\w\-]+)/", TEMPLATE))


def lambda_dirs():
    return {p.parent.name for p in ROOT.glob("*/app.py")}


class TemplateTests(unittest.TestCase):
    def test_todo_CodeUri_do_template_existe(self):
        missing = {d for d in declared_dirs() if not (ROOT / d / "app.py").is_file()}
        self.assertFalse(missing, f"Pastas declaradas no template sem app.py: {missing}")

    def test_cada_lambda_do_template_define_lambda_handler(self):
        for directory in sorted(declared_dirs()):
            with self.subTest(lambda_dir=directory):
                tree = ast.parse((ROOT / directory / "app.py").read_text(encoding="utf-8"))
                names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
                self.assertIn("lambda_handler", names)

    def test_handlers_do_template_apontam_para_app_lambda_handler(self):
        handlers = set(re.findall(r"Handler:\s*(\S+)", TEMPLATE))
        self.assertEqual(handlers, {"app.lambda_handler"})

    def test_lambdas_orfas_conhecidas(self):
        orphans = lambda_dirs() - declared_dirs()
        self.assertEqual(orphans, ORPHANS,
                         "Lambda nova sem registro no template (ou órfã religada): atualize ORPHANS.")

    def test_rotas_admin_ficam_sob_o_prefixo_admin(self):
        """O Authorizer só barra não-admins em ARNs com '/admin/'."""
        admin_functions = {"get_admin_moderation", "post_admin_moderation"}
        for directory in admin_functions:
            block = re.search(rf"CodeUri:\s*{directory}/.*?(?=\n  \w+Function:|\Z)", TEMPLATE, re.S).group(0)
            with self.subTest(lambda_dir=directory):
                self.assertIn("Path: /admin/", block)


if __name__ == "__main__":
    unittest.main()
