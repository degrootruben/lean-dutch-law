# Roadmap

v1 checks the tagged cross-references in the current version of every Dutch national regeling.
Next, roughly in order of value:

1. **Raw XML hosting (later).** Put the gzipped XML cache (about 250 MB of files; 364 MB on disk) in an object store
   such as a Cloudflare R2 bucket, with checksums, so contributors can skip the 6.5-hour
   download. Not set up yet.
2. **Reproducibility.** Pin the snapshot date in one place, publish SHA-256 checksums of the
   inputs (SRU pages, BWBIdList, XML) and of `results/`, so anyone can confirm a rerun matches.
3. **Incremental updates.** Use the SRU feed of changed regelingen to refetch only what changed
   and rebuild only the affected modules, instead of a full snapshot.
4. **Version history.** v1 knows only the toestand in force on one date. Checking references
   against the version in force when they were written needs all toestanden (the BWB has them;
   [Moonlit](https://www.moonlit.ai) offers a commercial dataset with versions).
5. **Leden and onderdelen.** Check the lid and onderdeel named in a link, not only the artikel.
6. **EU targets.** Check CELEX references against EUR-Lex, not only their form.
7. **Better textual citations.** The heuristic for untagged citations has a measured precision
   of 8% to 15%. It needs a better parser for Dutch citation forms and a larger judged sample.
8. **Repealed targets.** Decide how to classify references to `vervallen` articles.
9. **Dutch-language README**, for the people this is most useful to.
