"""Print styles of the roteiro and the study guide (A4, sans serif, safe in black and white)."""

CSS = """
@font-face { font-family: "Quicksand"; src: url("@FONT@"); font-weight: 300 700; }
@page { size: A4; margin: 11mm 13mm 12mm; }
* { box-sizing: border-box; print-color-adjust: exact; -webkit-print-color-adjust: exact; }
html { color: #1f1b2e; font: 9.3pt/1.33 "Inter", "Noto Sans", "DejaVu Sans", sans-serif; }
body { margin: 0; }
/* Black-and-white safe: text and lines are dark purples (grey <= 40%); the tints are only a bonus.
   Boxes differ by border style (solid / dashed) and by label, never only by colour. */
header { display: flex; justify-content: space-between; align-items: baseline;
  border-bottom: 1.6pt solid #6d28d9; padding-bottom: 3pt; margin-bottom: 7pt; }
header h1 { font: 700 16pt/1.1 "Quicksand", sans-serif; margin: 0; color: #2e1065; }
header .meta { font-size: 8pt; color: #4b4566; }
.block { margin-top: 9pt; }
.block-title { display: flex; align-items: center; gap: 7pt; break-after: avoid;
  font: 700 12.5pt/1.2 "Quicksand", sans-serif; color: #2e1065; }
.num { display: inline-flex; align-items: center; justify-content: center; min-width: 17pt;
  height: 17pt; padding: 0 4pt; border-radius: 9pt; background: #6d28d9; color: #fff;
  font: 700 9pt/1 "Quicksand", sans-serif; }
.tag { font: 700 6.8pt/1 "Quicksand", sans-serif; text-transform: uppercase; letter-spacing: .06em;
  color: #5b21b6; border: .8pt solid #6d28d9; padding: 2pt 5pt; border-radius: 7pt; }
.section { margin: 5pt 0 0 0; padding-left: 9pt; border-left: 2pt solid #8b5cf6; break-inside: avoid; }
.section-title { font: 700 10.3pt/1.25 "Quicksand", sans-serif; color: #3b1380; margin: 0 0 2pt;
  break-after: avoid; }
.section-title .n { color: #6d28d9; margin-right: 4pt; }
ul.points { list-style: none; margin: 0; padding: 0; }
ul.points > li { margin: 0 0 3.5pt; padding-left: 10pt; position: relative; }
ul.points > li::before { content: ""; position: absolute; left: 0; top: .5em; width: 4pt;
  height: 4pt; border-radius: 50%; background: #6d28d9; }
.tech { color: #1f1b2e; }
.eli5 { margin-top: 1pt; color: #4c1d95; }
.eli5 b { font: 700 6.6pt/1 "Quicksand", sans-serif; letter-spacing: .06em; color: #4c1d95;
  border: .7pt solid #6d28d9; padding: 1pt 3.5pt; border-radius: 5pt; margin-right: 4pt;
  vertical-align: 1pt; }
code { font: 8.4pt "JetBrains Mono", "DejaVu Sans Mono", monospace; background: #f3f0fb;
  padding: 0 2.5pt; border-radius: 3pt; }
.box { margin: 4pt 0 1pt; padding: 4pt 8pt; border-radius: 5pt; break-inside: avoid; }
.box.media { background: #f5f3ff; border: 1.2pt solid #6d28d9; }
.box.remember { background: #fffbeb; border: 1.2pt dashed #6d28d9; }
.box-title { font: 700 7.4pt/1 "Quicksand", sans-serif; text-transform: uppercase; letter-spacing: .07em;
  margin-bottom: 3pt; color: #4c1d95; }
.box ul { list-style: none; margin: 0; padding: 0; }
.box li { margin: 1pt 0; }
.chip { font: 600 8pt "JetBrains Mono", "DejaVu Sans Mono", monospace; color: #4c1d95;
  border: .7pt solid #6d28d9; padding: 0 4pt; border-radius: 4pt; }
"""

STUDY_CSS = """
@page { size: A4; margin: 15mm 16mm 16mm; }
html { font-size: 10pt; line-height: 1.45; }
h1 { font: 700 21pt/1.15 "Quicksand", sans-serif; color: #2e1065; margin: 0 0 4pt;
  border-bottom: 1.6pt solid #6d28d9; padding-bottom: 5pt; }
h2 { font: 700 14.5pt/1.2 "Quicksand", sans-serif; color: #2e1065; margin: 17pt 0 4pt; break-after: avoid; }
h3 { font: 700 11.5pt/1.25 "Quicksand", sans-serif; color: #3b1380; margin: 11pt 0 3pt;
  padding-left: 8pt; border-left: 2.5pt solid #8b5cf6; break-after: avoid; }
h4 { font: 700 10.2pt/1.25 "Quicksand", sans-serif; color: #4c1d95; margin: 8pt 0 2pt; break-after: avoid; }
p { margin: 0 0 5pt; }
ul, ol { margin: 0 0 6pt; padding-left: 15pt; }
li { margin: 0 0 2.5pt; }
li::marker { color: #6d28d9; }
hr { border: 0; border-top: 1pt solid #8b5cf6; margin: 12pt 0; }
strong { color: #1f1b2e; }
blockquote { margin: 8pt 0 10pt; padding: 6pt 10pt; border-left: 3pt solid #6d28d9; border: 1pt solid #6d28d9;
  border-left-width: 3pt; border-radius: 5pt; background: #f5f3ff; break-inside: avoid; }
blockquote p { margin: 0; }
a { color: #4c1d95; text-decoration: underline; }
strong.todo { color: #7c2d12; border: .7pt dashed #7c2d12; padding: 0 3pt; border-radius: 3pt; }
pre { background: #f6f4fc; border: .9pt solid #6d28d9; border-radius: 5pt; padding: 6pt 8pt;
  font: 8.3pt/1.4 "JetBrains Mono", "DejaVu Sans Mono", monospace; white-space: pre-wrap;
  break-inside: avoid; margin: 4pt 0 7pt; }
pre code { background: none; padding: 0; font: inherit; }
table { border-collapse: collapse; margin: 5pt 0 8pt; font-size: 9pt; break-inside: avoid; }
th { text-align: left; background: #ede9fe; color: #2e1065; border: .9pt solid #6d28d9; padding: 3pt 7pt; }
td { border: .9pt solid #8b5cf6; padding: 3pt 7pt; vertical-align: top; }
"""
