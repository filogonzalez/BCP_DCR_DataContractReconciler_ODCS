import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import apoyo  # noqa: F401,E402  (prepara sys.path con scripts/ci)
import unittest

from apoyo import cliente
import pr_de_commit as mod


def pr(numero, mergeado=True, base="main", merge="m" * 40):
    return {
        "number": numero,
        "merged_at": "2026-11-22T10:00:00Z" if mergeado else None,
        "merge_commit_sha": merge,
        "head": {"sha": "h" * 40},
        "base": {"ref": base},
        "user": {"login": "filogonzalez"},
    }


class PrDeCommitTest(unittest.TestCase):
    def test_elige_el_pr_mergeado_a_main(self):
        cli, _ = cliente({("GET", "/commits/abc/pulls"): (200, [
            pr(4, mergeado=False), pr(5, base="otra-rama"), pr(6)])})
        resumen = mod.pr_para_commit(cli, "abc")
        self.assertEqual(resumen["pr"], 6)
        self.assertEqual(resumen["merge_sha"], "m" * 40)
        self.assertEqual(resumen["autor"], "filogonzalez")

    def test_commit_sin_pr_mergeado_falla(self):
        cli, _ = cliente({("GET", "/commits/abc/pulls"): (200, [])})
        with self.assertRaises(mod.SinPrMergeado):
            mod.pr_para_commit(cli, "abc")

    def test_pr_por_numero_exige_merge(self):
        cli, _ = cliente({("GET", "/pulls/8"): (200, pr(8, mergeado=False))})
        with self.assertRaises(mod.SinPrMergeado):
            mod.pr_por_numero(cli, 8)
        cli, _ = cliente({("GET", "/pulls/8"): (200, pr(8))})
        self.assertEqual(mod.pr_por_numero(cli, 8)["pr"], 8)


if __name__ == "__main__":
    unittest.main()


class PrincipalSinPrTest(unittest.TestCase):
    """Un push a main sin PR mergeado se omite con aviso cuando el workflow lo permite."""

    def _correr(self, argv):
        import io
        import os
        import tempfile
        from contextlib import redirect_stderr, redirect_stdout
        from unittest import mock

        cli, _ = cliente({("GET", "/commits/abc/pulls"): (200, [])})
        with tempfile.NamedTemporaryFile("r+", suffix=".txt") as salida, \
                mock.patch.dict(os.environ, {"GITHUB_OUTPUT": salida.name}), \
                mock.patch.object(mod._github.ClienteGitHub, "desde_entorno", return_value=cli), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            codigo = mod._principal(argv)
            salida.seek(0)
            return codigo, salida.read(), out.getvalue()

    def test_sin_permiso_es_error(self):
        codigo, salidas, _ = self._correr(["resolver", "--sha", "abc"])
        self.assertEqual(codigo, 1)
        self.assertEqual(salidas, "")

    def test_con_permiso_sale_en_cero_con_salidas_vacias(self):
        codigo, salidas, out = self._correr(["resolver", "--sha", "abc", "--permitir-sin-pr"])
        self.assertEqual(codigo, 0)
        self.assertIn("pr=", salidas)
        self.assertIn("::notice::", out)
