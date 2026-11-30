# Bundled drawing font

`NotoSansSC-Regular.ttf` is a static `wght=400` instance of Noto Sans SC,
bundled so engineering drawings can contain Chinese text without requiring a
system font. The upstream font is licensed under the SIL Open Font License
1.1; the full license is in `OFL.txt`.

- Upstream: https://github.com/notofonts/noto-cjk
- Source file: `Sans/Variable/TTF/NotoSansSC-VF.ttf`
- Instance: `fontTools.varLib.instancer` with `wght=400`
- Font family after instancing: `Noto Sans SC Regular`

ReportLab cannot embed the CFF/OTTO build of this family, so keep the static
TrueType file here. If the font is missing, the drawing exporter falls back to
the built-in ASCII PDF writer and refuses to render non-ASCII annotations.