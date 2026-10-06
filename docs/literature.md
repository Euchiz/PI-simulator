# The literature registry

Every paper the project cites, with its full text at hand, so an agent checks what a paper says
instead of reciting it.

The failure it exists to stop: an agent thinks of a reference, has no copy, and fills in the
details from memory, writing *"I don't have this paper at hand, but it reports…"*. Then a
plausible-sounding number reaches a slide. With the registry there are only two honest outcomes. The
paper is here and the agent quotes the text with a page number, or the paper is **wanted**, and the
agent says so.

```bash
lab lit find PORE-cupine              # by method name, title, author, year, topic
lab lit show aw2020porecupine         # record + card (what it says, with page refs)
lab lit grep aw2020porecupine 'one-class SVM'     # check a detail; hits come with page numbers
lab lit grep --all 'AcIm'             # which of our papers say this?
lab lit text aw2020porecupine --pages 3-5
lab lit add 10.1093/nar/gkae1117      # register by DOI; full text fetched when open access
lab lit add --pdf paper.pdf --move    # register a PDF you hold; identified from its own text
lab lit want <doi> --why "…"          # we need it and cannot get it
lab lit attach <id> <pdf> [--supp]    # supply the PDF for a wanted paper, or add a supplement
lab lit list --wanted | --no-card
```

## One directory per paper

```
$LAB_LIT_DIR/<id>/paper.pdf     the paper
                  paper.txt     its text; pages separated by form feeds, so grep can say "p.5"
                  supp1-*.pdf   supplements (and their .txt)
                  CARD.md       what it says: claims with page refs, method, data, caveats
                  meta.json     the raw Crossref/OpenAlex record
```

The database (`$LAB_HOME/literature.db`) stores paths relative to `$LAB_LIT_DIR`, so the store moves
with one `mv` and one line in `lab.env`. Ids look like `aw2020porecupine` (first author, year, then the
method name or first title word). `--aliases` holds the names agents will actually search by
(`PORE-cupine`). Searching for `porecupine`, `PORE-cupine` or `pore cupine` finds it either way.

## Why each record is checked against the PDF

A PDF's file name says nothing reliable about its contents. The first real collection had a
`TPP.pdf` that was another paper's supplement, a `curlcake_IVT_protocol.pdf` that was a DRS-error
paper, and a `RASPv2.pdf` that was a 2 KB bot-check web page saved under a `.pdf` name. So:

- A file that is not a PDF is refused outright.
- A PDF given with a DOI must contain that record's title on its first pages. If it doesn't, the add
  is refused unless `--force` is passed.
- A PDF with no DOI is identified from its own text: first the DOIs printed on it, then a title
  search. A candidate is accepted only if at least 80% of its title words appear on the first pages.
  If nothing matches it says so, rather than guessing.

Identifiers get the same treatment. OpenAlex merges a preprint with its published version, and it
once gave a 2026 Nature Methods paper the PMID of its 2025 bioRxiv preprint. So PMID and PMCID come
from an exact-DOI match at Europe PMC. A PMID from anywhere else is accepted only once PubMed confirms
it carries the same DOI.

## Getting full text without a person

`lab lit add <doi>` tries, in order:
1. The open-access PDF that OpenAlex lists.
2. For bioRxiv/medRxiv, the preprint's JATS full text from the bioRxiv API. Their PDF links answer
   scripts with a bot check and then rate-limit the whole host, so they are never requested.
3. The Europe PMC full-text XML, if the paper is in PMC.

Text-only papers split by section, so their grep hits read `§3`, not `p.3`. If none of the three works,
the paper is registered **wanted**, with its abstract. The daily health check mentions a newly wanted
paper once, and only that day; a standing wanted list is backlog, not news.

## Cards

A card is written **from the text**, never from memory. Every claim and number carries a page ref,
and numbers are quoted exactly as printed. It starts as `DRAFT`. Someone other than the writer checks
the page refs, then runs `lab lit update <id> --verified --verified-how "…"`. `lab lit show` prints
the card when there is one, and the abstract otherwise.

Two things about the text layer every reader should know:
- **p.N is the N-th page of the PDF file**, not the journal's printed page number. A journal article
  that starts on page 17 has its first page at p.1 here.
- **Superscripts are flattened.** `10^7 states` comes out as `107 states`, and `3′ UTR` as `30 UTR`.
  Check any exponent against the PDF itself before copying a number.

The card is a convenience. The text is the source, so before relying on a detail, grep for it.
