# Sample source files

These files are real downloadable fixtures. They live outside `.chalkboard/`; the demo copies them into its ordinary `sample-files/` source directory and references those paths. Existing source files are never overwritten by the demo generator.

| File | Contents |
| --- | --- |
| [dog.jpg](dog.jpg) | A real 1500 × 1000 dog photograph; attribution below |
| [sample.xlsx](sample.xlsx) | Genuine OOXML workbook with Measurements (30 runs) and Overview tabs, including summary formulas |
| [sample.docx](sample.docx) | Genuine OOXML Word report with headings and several paragraphs |
| [long-notes.md](long-notes.md) | 150 fictional experiment records and a wide final line for scrollbar testing |
| [results.csv](results.csv) | 100 fictional measurement rows |

Word and Excel are currently collapsed file references in the prototype. These fixtures do not imply document editing support. Office fixtures were generated specifically for this project using Python's standard ZIP/XML libraries; all measurement values and report text are synthetic.

## Photograph attribution

**Golden-retriever-carlos-bei-der-dummyarbeit.jpg**, photograph by **Dirk Vorderstraße** (5 August 2012), licensed under [Creative Commons Attribution 3.0 Unported](https://creativecommons.org/licenses/by/3.0/).

- [Original source and license statement](https://commons.wikimedia.org/wiki/File:Golden-retriever-carlos-bei-der-dummyarbeit.jpg)
- [Photographer's Commons profile](https://commons.wikimedia.org/wiki/User:Vorderstrasse)
- [Original JPEG download](https://upload.wikimedia.org/wikipedia/commons/6/61/Golden-retriever-carlos-bei-der-dummyarbeit.jpg)

Downloaded 28 December 2026. The image bytes are unchanged; the local filename is `dog.jpg`. Cropping inside Chalkboard changes presentation only. Redistribute this attribution alongside the image.
