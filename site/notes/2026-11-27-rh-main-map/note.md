# The whole map

The main pin's `riemannHypothesis` stands on a world of its own: {{results.places}} places and {{results.edges}} "stands on" edges. Here every one of them is placed. Height is the rank, as everywhere in MathRPG. Across the floor, two places lie close when the sets of places they stand on overlap a lot (the Jaccard metric).

# How it was laid out

- Each place's closure is summarised by a MinHash signature of {{results.minhash_k}} numbers, passed up the ranks layer by layer. This took about {{results.signature_minutes}} minutes on one PC.
- The floor comes from pivot MDS with {{results.pivots}} pivots chosen at random (seed {{results.pivot_seed}}).
- Pivots chosen as far apart as possible, the method we use for small worlds, fail here. In a whole library {{results.share_pairs_at_d_1}} of all pairs share nothing at all (distance exactly 1), and the farthest-first rule keeps picking such places. The layout then collapses.
- How well the floor keeps distances, measured on sampled pairs that share something (Spearman): {{results.spearman_all_pairs_d_below_1}} over all places, {{results.spearman_rank_50_up_d_below_1}} from rank 50 up, {{results.spearman_rank_150_up_d_below_1}} from rank 150 up. The high, deep part of the map is drawn most faithfully.

# What it shows

Seen from above, the places form a ring. The longest chain, at rank {{results.chain_rank}}, starts at the blue tip where Mathlib's places sit and winds around the ring as it climbs. The ring is mostly depth bent into a circle: the mean angle of each band of 25 ranks turns steadily with rank (about −142° at rank 0–24, 7° at 150–174, −80° at 325–349; circular mean around the centroid of all 1,010,172 places of the library at this pin), while the distance from the centre stays about the same. Places mostly share foundations with places of similar depth, and a two-dimensional layout bends such a one-way gradient into a curve, a known effect of multidimensional scaling (the horseshoe effect). So going around the ring mostly means going deeper; across the ring, places of the same depth that stand on different things lie apart. The second route, Masullo's, has a map of {{results.masullo_map_places}} places (its `riemannHypothesis` and its GRH statement together), in the note of the same day.

The pictures are shown with the author's permission; the formalisation still has no free licence. The coordinates file (15 MB) is not on the site; the commands below rebuild it.

# Walk the summit

The map's top is also a world in the game: [open the summit](../../game/web/world3d/index.html?scene=rh). It holds the {{results.summit_places}} places of rank {{results.summit_floor}} or more that `riemannHypothesis` stands on, with the roads between them, placed on the same Jaccard ground as these pictures. The longest chain is drawn whole, in gold: its {{results.summit_chain_places}} places go on below the summit down to rank 0, where Lean's ground of logic and the three axioms begins. Everything else below rank {{results.summit_floor}}, Mathlib included, is left out, so the world stays light enough for a browser ({{results.summit_roads}} roads in all).

> **Following the longest chain may not be enough to understand the proof.** The chain shows how deep the proof goes, not where its ideas are. It is also one of possibly many chains of the same length: where several are equally long, our tool takes the one whose next name comes first. The key idea can sit off the chain, in a short step that many places stand on.

Under the summit the development meets Mathlib's Reciprocity world through {{results.gateways_reciprocity}} gateways. The highest of them is `{{results.top_gateway}}`, at rank {{results.top_gateway_rank}}: the residue of the Dedekind zeta function, which is also the highest place in all of Mathlib. The formalisation uses another Mathlib pin than the game, so these crossings are shown on the atlas but not walked.

**Rank rule.** The ranks on this page were measured with {{results.rank_rule}}; the rules and their versions are in `rank/RULES.md` in the repository. Since 28 November 2026 Mathlib's own lemmas under `List`, `Option`, `Char` and three other core heads count as places (rule v2). In MathRPG's Mathlib table quadratic reciprocity now stands at 154 instead of 84. This environment ran on a machine that no longer exists, so it was not measured again.
