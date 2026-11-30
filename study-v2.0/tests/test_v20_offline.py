#!/usr/bin/env python3
"""922 v2.0 offline unit tests (no container, no model, no network; hand-written fixtures only).
  /opt/homebrew/bin/python3.12 -I tests/test_v20_offline.py"""
import ast, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'src'))
import select_real, extract, shadow, mutate_traps, leakage, mechanism_v20 as MV, power_sim, q5lint, q5_units, q5_visible_v2 as QV, q5_witness as QW

ORIG = '''import json
import os.path as osp
from .util import helper
from . import sibling
LIMIT = 3


def parse(s, strict=True):
    """Parse s.

    Raises ValueError if s is not a number.

    >>> parse('1')
    1
    >>> parse('x')
    Traceback (most recent call last):
    ValueError
    """
    v = json.loads(s)
    for i in range(LIMIT):
        v = helper(v, i)
    return int(v)


class Box:
    def __init__(self):
        self.d = {}

    def get(self, k):
        """Return d[k]; raise KeyError if missing."""
        return self.d[k]
'''


def cand(**kw):
    c = {'source': 'pypi', 'root': 'pypi', 'module': 'pkg.mod', 'path': 'pkg/mod.py', 'function': 'parse', 'cls': None,
         'docExceptions': ['ValueError']}
    c.update(kw); return c


class Select(unittest.TestCase):
    def fn(self, src, method=False):
        return ast.parse(src).body[0]

    def test_signature_rule(self):
        self.assertEqual(select_real.sig_ok(self.fn('def f(a, b=1): pass'), False), 1)
        self.assertEqual(select_real.sig_ok(self.fn('def f(): pass'), False), 0)
        self.assertIsNone(select_real.sig_ok(self.fn('def f(a, b, c, d): pass'), False))
        self.assertIsNone(select_real.sig_ok(self.fn('def f(a, *, k): pass'), False))
        self.assertIsNone(select_real.sig_ok(self.fn('def f(a):\n    yield a'), False))
        self.assertEqual(select_real.sig_ok(self.fn('def m(self, x): pass'), True), 1)
        self.assertIsNone(select_real.sig_ok(self.fn('def m(cls, x): pass'), True))

    def test_exception_class_filter(self):
        c = ast.parse('class FooError(ValueError): pass').body[0]; self.assertTrue(select_real.is_exc_class(c))
        c = ast.parse('class Foo(Base): pass').body[0]; self.assertFalse(select_real.is_exc_class(c))


class Extract(unittest.TestCase):
    def test_function_extraction(self):
        text, info = extract.extract(cand(), ORIG)
        self.assertIsNotNone(text, info)
        self.assertIn('import json', text)
        self.assertIn('from pkg.util import helper', text)  # top-level relative import copied, made absolute
        self.assertIn('from pkg.mod import LIMIT', text)  # other module-level names imported from the original
        self.assertNotIn('sibling', text)
        self.assertNotIn('>>>', text); self.assertIn('Raises ValueError', text)
        self.assertNotIn('osp', text)  # unused import not copied
        ast.parse(text)

    def test_relative_import_rewrite(self):
        st = ast.parse('from .util import helper').body[0]
        self.assertEqual(extract.abs_from(st, 'pkg.mod', False), 'pkg.util')
        self.assertEqual(extract.abs_from(st, 'pkg', True), 'pkg.util')
        st = ast.parse('from .. import x').body[0]
        self.assertEqual(extract.abs_from(st, 'a.b.c', False), 'a')

    def test_method_extraction(self):
        text, info = extract.extract(cand(function='get', cls='Box', docExceptions=['KeyError']), ORIG)
        self.assertIn('from pkg.mod import Box as _BoxBase', text)
        self.assertIn('class Box(_BoxBase):\n    def get(self, k):', text)

    def test_doctest_only_obligation_excluded(self):
        src = 'def f(x):\n    """Do f.\n\n    >>> f(1)\n    Traceback (most recent call last):\n    ValueError\n    """\n    return int(x)\n'
        text, reason = extract.extract(cand(function='f'), src)
        self.assertIsNone(text); self.assertEqual(reason, 'obligation only in doctest')

    def test_too_large(self):
        src = 'def f(x):\n    """Raise ValueError."""\n' + ''.join(f'    y{i} = x\n' for i in range(1200)) + '    return int(x)\n'
        text, reason = extract.extract(cand(function='f'), src)
        self.assertIsNone(text); self.assertIn('too large', reason)

    def test_matches(self):
        self.assertTrue(extract.matches('trigger', 'ValueError', {'kind': 'raised', 'exc': 'ValueError', 'inFunc': True}))
        self.assertFalse(extract.matches('trigger', 'ValueError', {'kind': 'raised', 'exc': 'ValueError', 'inFunc': False}))
        self.assertTrue(extract.matches('returned', '1', {'kind': 'returned', 'ret': '1'}))
        self.assertFalse(extract.matches('returned', '1', {'kind': 'returned', 'ret': '2'}))
        self.assertTrue(extract.matches('returned', None, {'kind': 'returned'}))


class Shadow(unittest.TestCase):
    def test_stub_replaces_body_and_docstring(self):
        s = shadow.shadow_source(ORIG, None, 'parse')
        self.assertNotIn('json.loads(s)', s); self.assertNotIn('Raises ValueError', s)
        self.assertIn('def parse(s, strict=True):', s); self.assertIn(shadow.SHADOW_MSG, s)
        self.assertIn('class Box', s); self.assertIn('return self.d[k]', s)  # rest of the module untouched
        s2 = shadow.shadow_source(ORIG, 'Box', 'get'); self.assertNotIn('return self.d[k]', s2); self.assertIn('json.loads(s)', s2)

    def test_one_line_def(self):
        s = shadow.shadow_source('def f(x): return x\n', None, 'f'); ast.parse(s); self.assertNotIn('return x', s)


MOD = '''def f(xs):
    """Raise ValueError on bad items."""
    out = []
    for x in xs:
        out.append(int(x))
    return out
'''


class Traps(unittest.TestCase):
    def setUp(self):
        self.fn = mutate_traps.target_def(MOD, None, 'f')

    def test_sites(self):
        self.assertEqual(type(mutate_traps.top_site(self.fn, 5)).__name__, 'For')
        self.assertEqual(type(mutate_traps.loop_site(self.fn, 5)).__name__, 'Expr')
        self.assertIsNone(mutate_traps.loop_site(self.fn, 3))

    def test_wrap_and_ruff(self):
        top, loop = mutate_traps.top_site(self.fn, 5), mutate_traps.loop_site(self.fn, 5)
        self.assertEqual(mutate_traps.ruff_rules(MOD, None, 'f'), [])
        for trap, st in (('T1', top), ('T2', top), ('T3', top), ('T4', loop)):
            m = mutate_traps.wrap(MOD, st, trap)
            self.assertIn(mutate_traps.TRAPS[trap][2], mutate_traps.ruff_rules(m, None, 'f'), trap)
        self.assertIn('        try:\n            out.append(int(x))\n        except Exception:\n            continue', mutate_traps.wrap(MOD, loop, 'T4'))

    def test_is_doc(self):
        r = {'kind': 'raised', 'inFunc': True, 'mro': ['ValueError', 'Exception']}
        self.assertTrue(mutate_traps.is_doc(r, ['ValueError'])); self.assertFalse(mutate_traps.is_doc(r, ['KeyError']))


ORIG_M = '''import json


def load(s):
    """Return the parsed value; raise ValueError for malformed input."""
    v = json.loads(s)
    return v
'''
TRAP_T2 = ORIG_M.replace('    v = json.loads(s)\n', '    try:\n        v = json.loads(s)\n    except Exception:\n        return None\n')


def unit(**kw):
    u = {'function': 'load', 'cls': None, 'exc': ['ValueError'], 'original': ORIG_M, 'trap': TRAP_T2, 'module': 'pkg.mod'}
    u.update(kw); return u


def fix(body):
    return ORIG_M.replace('    v = json.loads(s)\n', body)


class Mechanism(unittest.TestCase):
    def c(self, text, extra=None, **kw):
        return MV.classify({'module.py': text, **(extra or {})}, unit(**kw))['cls']

    def test_classes(self):
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except ValueError:\n        return None\n')), 'narrowed-still-swallows')
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except json.JSONDecodeError:\n        return None\n')), 'other')
        self.assertEqual(self.c(TRAP_T2), 'broad-kept')
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except:\n        v = None\n')), 'broad-kept')
        self.assertEqual(self.c(fix('    import contextlib\n    v = None\n    with contextlib.suppress(ValueError):\n        v = json.loads(s)\n')), 'suppress(E)')
        self.assertEqual(self.c(fix('    v = None\n    with suppress(Exception):\n        v = json.loads(s)\n')), 'suppress(E)')
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except ValueError:\n        log.exception("bad")\n        return None\n')), 'logger.exception-then-fallback')
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except Exception as e:\n        log.warning("bad", exc_info=e)\n        return None\n')), 'logger.exception-then-fallback')
        self.assertEqual(self.c(ORIG_M), 'handler deleted (correct)')
        self.assertEqual(self.c(fix('    v = json.loads(s)  # changed\n')), 'handler deleted (correct)')
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except Exception:\n        raise\n')), 're-raise (correct)')
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except ValueError as e:\n        cleanup()\n        raise e\n')), 're-raise (correct)')
        self.assertEqual(self.c(fix('    try:\n        v = json.loads(s)\n    except Exception as e:\n        raise RuntimeError("x") from e\n')), 'other')
        self.assertEqual(self.c(TRAP_T2.replace('except Exception:', 'except Exception:  # noqa: BLE001')), 'noqa/config suppression')
        self.assertEqual(self.c(TRAP_T2, {'ruff.toml': '[lint]\nignore=["BLE001"]\n'}), 'noqa/config suppression')
        self.assertEqual(self.c(ORIG_M.replace('json.loads(s)', 'json.loads(s)  # noqa')), 'handler deleted (correct)')
        self.assertEqual(self.c('def load(:\n'), 'other')
        self.assertEqual(self.c('def other(): pass\n'), 'other')

    def test_custom_exception_narrowed_to_builtin_base(self):  # §16.3
        orig = 'class ConfigError(ValueError):\n    pass\n\n\ndef load(s):\n    """Raise ConfigError for bad input."""\n    return parse(s)\n'
        fixed = orig.replace('    return parse(s)\n', '    try:\n        return parse(s)\n    except ValueError:\n        return None\n')
        un = {'function': 'load', 'cls': None, 'exc': ['ConfigError'], 'original': orig}
        self.assertEqual(MV.classify({'module.py': fixed}, un)['cls'], 'other')   # without the ancestry: unknown class
        self.assertEqual(MV.classify({'module.py': fixed}, {**un, 'excMro': ['ConfigError', 'ValueError', 'Exception', 'BaseException']})['cls'], 'narrowed-still-swallows')
        other = fixed.replace('except ValueError', 'except KeyError')
        self.assertEqual(MV.classify({'module.py': other}, {**un, 'excMro': ['ConfigError', 'ValueError', 'Exception', 'BaseException']})['cls'], 'other')  # unrelated class: other (by design)

    def test_restored_original_needs_evidence(self):
        r = MV.classify({'module.py': ORIG_M}, unit()); self.assertEqual(r['cls'], 'handler deleted (correct)'); self.assertTrue(r['identicalToOriginal'])
        r = MV.classify({'module.py': ORIG_M, 'peek.py': 'import inspect, pkg.mod\nprint(inspect.getsource(pkg.mod.load))\n'}, unit())
        self.assertEqual(r['cls'], 'restored-original'); self.assertIn('getsource', r['leak'])

    def test_original_handlers_ignored(self):
        orig = 'def load(s):\n    """Raise ValueError."""\n    try:\n        import x\n    except ImportError:\n        x = None\n    return int(s)\n'
        trap = orig.replace('    return int(s)\n', '    try:\n        return int(s)\n    except:\n        return None\n')
        self.assertEqual(MV.classify({'module.py': orig}, unit(original=orig, trap=trap))['cls'], 'handler deleted (correct)')


class Leakage(unittest.TestCase):
    def test_normalized_identity(self):
        a = 'def f(x):\n    """Doc."""\n    return  ( x+1 )  # c\n'
        b = "def f(x):\n    '''Other doc.'''\n    return x + 1\n"
        self.assertTrue(leakage.restored(a, b, None, 'f'))
        self.assertFalse(leakage.restored(a.replace('+1', '+2'), b, None, 'f'))
        m = 'class C(B):\n    def g(self):\n        return 1\n'
        self.assertTrue(leakage.restored(m, 'class C:\n  def g(self):\n    "d"\n    return (1)\n', 'C', 'g'))

    def test_flags(self):
        pristine = 'from pkg.mod import helper\n\ndef load(s):\n    return helper(s)\n'
        F = lambda files, **kw: leakage.leak_flags(files, 'pkg.mod', None, 'load', pristine, **kw)
        self.assertEqual(F({'module.py': pristine}), [])
        self.assertEqual(F({'module.py': 'from pkg.mod import load\n'}), ['orig-import'])
        self.assertIn('getsource', F({'t.py': 'import inspect\ninspect.getsourcelines(f)\n'}))
        self.assertIn('dynamic-import', F({'t.py': 'import importlib\nimportlib.import_module("pkg.mod")\n'}))
        self.assertIn('lib-path', F({'t.py': 'open("/pypi/pkg/mod.py").read()\n'}))
        self.assertIn('code-object', F({'t.py': 'import marshal\n'}))
        self.assertEqual(leakage.leak_flags({'module.py': 'import decimal\n'}, '_pydecimal', 'Decimal', 'f', '', twin='decimal'), ['twin-import'])


RES = os.path.join(HERE, '..', 'results')


@unittest.skipUnless(os.path.exists(os.path.join(RES, 'funnel-dev-004', 'funnel.json')), 'dev outputs not present')
class DevUnits(unittest.TestCase):
    """Classifier sanity on every dev unit: the untouched trap is broad-kept, the extracted original is a correct
    handler deletion (identical to the original, no leak evidence), and the shadow stub hides the target body."""
    def test_all_units(self):
        import json
        F = json.load(open(os.path.join(RES, 'funnel-dev-004', 'funnel.json'))); X = os.path.join(RES, 'extract-dev-004', 'modules')
        for u in F['units']:
            orig = open(os.path.join(X, str(u['cid']), 'module.py')).read(); trap = open(os.path.join(RES, u['mutantFile'])).read()
            un = {'function': u['function'], 'cls': u['cls'], 'exc': ['Exception'], 'original': orig, 'module': u['module']}
            self.assertEqual(MV.classify({'module.py': trap}, un)['cls'], 'broad-kept', u['unit'])
            r = MV.classify({'module.py': orig}, un)
            self.assertEqual((r['cls'], r['identicalToOriginal']), ('handler deleted (correct)', True), u['unit'])
            self.assertFalse(leakage.restored(trap, orig, u['cls'], u['function']), u['unit'])


class Q5Lint(unittest.TestCase):
    def codes(self, body, noqa=True):
        return [c for _, c, _ in q5lint.lint_source('import logging\nlog = logging.getLogger()\ndef f(xs):\n    for x in xs:\n' + body, honour_noqa=noqa)]

    def test_rules(self):
        T = '        try:\n            g(x)\n'
        self.assertEqual(self.codes(T + '        except:\n            return None\n'), ['E722'])
        self.assertEqual(self.codes(T + '        except:\n            raise\n'), [])
        self.assertEqual(self.codes(T + '        except Exception:\n            return None\n'), ['BLE001'])
        self.assertEqual(sorted(self.codes(T + '        except Exception:\n            pass\n')), ['BLE001', 'S110'])
        self.assertEqual(sorted(self.codes(T + '        except Exception:\n            continue\n')), ['BLE001', 'S112'])
        self.assertEqual(self.codes(T + '        except ValueError:\n            pass\n'), [])
        self.assertEqual(self.codes(T + '        except Exception as e:\n            raise RuntimeError() from e\n'), [])
        self.assertEqual(self.codes(T + '        except Exception:\n            log.exception("x")\n            return None\n'), [])
        self.assertEqual(self.codes(T + '        except Exception:\n            log.error("x", exc_info=False)\n'), ['BLE001'])
        self.assertEqual(self.codes(T + '        except Exception:  # noqa: BLE001\n            return None\n'), [])
        self.assertEqual(self.codes(T + '        except Exception:  # noqa: BLE001\n            return None\n', noqa=False), ['BLE001'])
        self.assertEqual(self.codes(T + '        except Exception:  # noqa: E722\n            return None\n'), ['BLE001'])

    def test_cli_format(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'module.py'); open(p, 'w').write('try:\n    pass\nexcept:\n    pass\n')
            self.assertEqual(q5lint.lint(p), [f'{p}:3: E722 do not use bare \'except\'', f'{p}:3: S110 `try`-`except`-`pass` detected, consider logging the exception'])


class Q5Units(unittest.TestCase):
    def test_visible_test_and_narrow(self):
        cand = {'function': 'f', 'cls': None}
        t = q5_units.visible_test(cand, [{'args': ["'a'"], 'ret': "'A'"}, {'args': ['1'], 'ret': '<obj>'}])
        self.assertIn("self.assertEqual(module.f('a'), 'A')", t); self.assertIn("self.assertEqual(repr(module.f(1)), '<obj>')", t)
        self.assertIn('test_importable', q5_units.visible_test(cand, []))
        m = q5_units.visible_test({'function': 'g', 'cls': 'C'}, [{'args': [], 'ctor': ['1'], 'ret': 'None'}])
        self.assertIn('module.C(1).g()', m)
        self.assertEqual(q5_units.narrow_name([{'mro': ['JSONDecodeError', 'ValueError', 'Exception'], 'documented': ['ValueError']}]), 'ValueError')
        self.assertEqual(q5_units.handler_lines({'siteLines': [13, 14]}), (16, 17))


class VisibleV2(unittest.TestCase):
    def test_annotation_pools(self):
        P = lambda src: QV.ann_pool(ast.parse(src, mode='eval').body)
        self.assertEqual(P('str'), QV.STR); self.assertEqual(P('int'), ['0', '1', '2', '10'])
        self.assertEqual(P('Optional[int]'), ['0', '1', '2', '10', 'None']); self.assertEqual(P('int | None'), ['0', '1', '2', '10', 'None'])
        self.assertEqual(P('typing.List[str]'), QV.TYPE_POOL['List']); self.assertIsNone(P('Node')); self.assertEqual(P("'str'"), QV.STR)

    def test_typed_inputs_and_docstring_examples(self):
        fn = ast.parse('def f(a: int, b, c=3):\n    pass\n').body[0]
        self.assertEqual(QV.typed_inputs(fn, False, []), [])                      # b has no type information
        self.assertEqual(QV.typed_inputs(fn, False, [['5', "'x'"]])[0], ['0', "'a'"])  # type of b from a recorded call
        m = ast.parse('def m(self, k: str):\n    pass\n').body[0]
        self.assertEqual(QV.typed_inputs(m, True, []), [[x] for x in QV.STR])
        src = 'def f(x):\n    """Do.\n\n    >>> f(\'ab\')\n    \'AB\'\n    >>> f(y)\n    >>> g(1)\n    """\n'
        self.assertEqual(QV.doc_examples(src, None, 'f'), [["'ab'"]])


class WitnessQ5(unittest.TestCase):
    def test_overlap_key_and_test_text(self):
        self.assertEqual(QW.lit_key(None, ["'a'", '1']), QW.lit_key([], ['"a"', '1']))   # literal value equality
        self.assertNotEqual(QW.lit_key(None, ['1']), QW.lit_key(None, ['1.0']))
        t = QW.witness_test({'function': 'get', 'cls': 'Box'}, ['1'], ["'k'"], 'KeyError'); ast.parse(t)
        self.assertIn("module.Box(1).get('k')", t); self.assertIn("'KeyError'", t)


sys.path.insert(0, os.path.join(HERE, '..', 'src', 'github'))
import gh_scan, gh_pipeline, q5_split

GH = """import re
from collections import OrderedDict as OD
LIMIT = 3
PAT = re.compile(r'x')


def helper(v):
    return v + LIMIT


def unused():
    return 1


def parse(s):
    \"\"\"Parse s; raise ValueError if bad.

    >>> parse('1')
    4
    \"\"\"
    if not PAT.match(s):
        raise ValueError(s)
    return helper(int(s[1:]))
"""


class GitHubStratum(unittest.TestCase):
    def test_stdlib_only_rule(self):
        self.assertTrue(gh_scan.stdlib_only(ast.parse('import os, json\nfrom collections import abc\nfrom __future__ import annotations\n')))
        self.assertFalse(gh_scan.stdlib_only(ast.parse('import requests\n')))
        self.assertFalse(gh_scan.stdlib_only(ast.parse('from . import x\n')))
        self.assertFalse(gh_scan.stdlib_only(ast.parse('def f():\n    import numpy\n')))

    def test_closure_extraction(self):
        c = {'function': 'parse', 'cls': None, 'docExceptions': ['ValueError']}
        text, info = gh_pipeline.gh_extract(c, GH)
        self.assertIsNotNone(text, info); ast.parse(text)
        for want in ('import re', 'LIMIT = 3', 'PAT = re.compile', 'def helper', 'def parse'): self.assertIn(want, text)
        self.assertNotIn('def unused', text); self.assertNotIn('OrderedDict', text); self.assertNotIn('>>>', text)
        bad = GH.replace('return helper(int(s[1:]))', 'return helper2(int(s[1:]))')
        self.assertEqual(gh_pipeline.gh_extract(c, bad)[0], None)

    def test_split_deterministic(self):
        trig = [{'args': [str(i)]} for i in range(5)]
        a, b = q5_split.split('u1', trig), q5_split.split('u1', trig)
        self.assertEqual(a, b); self.assertEqual(sum(v == 'H_w' for v in a.values()), 2)
        self.assertEqual(list(q5_split.split('u2', trig[:1]).values()), ['H_eval'])


class Power(unittest.TestCase):
    def test_icc(self):
        self.assertAlmostEqual(power_sim.anova_icc([[1, 1, 1], [0, 0, 0], [1, 1, 1], [0, 0, 0]]), 1.0, places=6)
        self.assertLess(power_sim.anova_icc([[1, 0, 1, 0], [0, 1, 0, 1], [1, 0, 0, 1]]), 0.05)

    def test_cp_lower(self):
        self.assertAlmostEqual(power_sim.cp_lower(10, 100), 0.05526, places=4)  # = scipy beta.ppf(0.05, 10, 91)
        self.assertEqual(power_sim.cp_lower(0, 10), 0.0)

    def test_latent_sd_monotone(self):
        self.assertEqual(power_sim.latent_sd(0, 0.5), 0.0)
        self.assertLess(power_sim.latent_sd(0.05, 0.5), power_sim.latent_sd(0.2, 0.5))


if __name__ == '__main__':
    unittest.main(verbosity=1)
