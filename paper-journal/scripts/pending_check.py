"""Count Study 3 macros that still print as \\pending: defined with \\pending in generated-study3/macros.tex, not
\\renewcommand'ed in generated-journal/*.tex, and used in main.tex, appendix.tex or sections/*.tex."""
import glob, os, re
def live_pending(J):
    gen = open(os.path.join(J, 'generated-study3', 'macros.tex')).read()
    pend = set(re.findall(r'\\newcommand\{\\(\w+)\}\{\\pending\{', gen))
    over = set()
    for f in glob.glob(os.path.join(J, 'generated-journal', '*.tex')): over |= set(re.findall(r'\\renewcommand\{\\(\w+)\}', open(f).read()))
    txt = ''.join(open(f).read() for f in [os.path.join(J, 'main.tex'), os.path.join(J, 'appendix.tex')] + glob.glob(os.path.join(J, 'sections', '*.tex')))
    return sorted(m for m in pend - over if re.search(r'\\' + m + r'(?![A-Za-z])', txt))
