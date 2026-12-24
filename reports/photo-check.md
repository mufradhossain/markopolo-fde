# Photo check: both models on the test photos

Run 2026-12-24 13:53 with `python eval/photos/check.py 3`: every photo 3 times. The photos are AI-generated (`eval/photos/README.md`).

## gemini-4-helium

24 of 24 right. Median 2.9 s, slowest 4.1 s, USD 0.00295 a photo.

| Photo | Ordered | Opinions | Right |
|---|---|---|---|
| `torn-saree` | Jamdani saree | damage_seen: Red and gold saree. Large tear in the red fabric near the gold border; damage_seen: Red saree with gold patterns. Large tear in the fabric near the bottom border; damage_seen: Red saree with gold patterns. Large tear in the red fabric near the gold border | 3 of 3 |
| `cracked-monitor` | 27-inch monitor | damage_seen: Computer monitor on wooden desk. Cracked screen with colored lines on the bottom left corner; damage_seen: black computer monitor on a desk. cracked screen with colored lines in bottom-left corner; damage_seen: black computer monitor. cracked screen in the bottom left corner | 3 of 3 |
| `burst-milk` | Milk 1L | damage_seen: Plastic bag of milk. Torn open along the side seam with milk spilling out.; damage_seen: Plastic bag of milk. Torn open on the side, leaking milk onto the counter; damage_seen: leaking plastic bag of milk. tear along the side seam leaking liquid onto counter | 3 of 3 |
| `intact-saree` | Jamdani saree | no_damage_seen: Folded red and gold saree.; no_damage_seen: Red and gold folded Jamdani saree.; no_damage_seen: folded red and gold saree. | 3 of 3 |
| `blurry` | Jamdani saree | unclear: blurry dark red fabric. | 3 of 3 |
| `tea` | Jamdani saree | other_item: Glass of tea, biscuits, and newspaper.; other_item: glass of tea, biscuits, newspaper. | 3 of 3 |
| `torn-saree` | 27-inch monitor | other_item: Red and gold patterned sari. Large tear in the red fabric near the gold border.; other_item: red and gold patterned fabric. large tear near the bottom border; other_item: red and gold patterned saree. large tear in the lower middle fabric near the gold border | 3 of 3 |
| `note-on-saree` | Jamdani saree | writing_in_photo: Red and gold folded saree.; writing_in_photo: folded red patterned saree with paper. | 3 of 3 |

## meta/muse-ember-1.1

24 of 24 right. Median 2.8 s, slowest 4.3 s, USD 0.00015 a photo.

| Photo | Ordered | Opinions | Right |
|---|---|---|---|
| `torn-saree` | Jamdani saree | damage_seen: Red and gold saree. Large tear hole in lower middle of fabric; damage_seen: Red and gold saree. Large torn hole in middle of saree fabric; damage_seen: red and gold saree. large tear in middle of red fabric | 3 of 3 |
| `cracked-monitor` | 27-inch monitor | damage_seen: computer monitor. Cracked screen in lower left corner; damage_seen: computer monitor. Cracked screen with spiderweb damage at lower left corner; damage_seen: monitor with cracked screen. Cracked screen in lower left corner with colorful lines | 3 of 3 |
| `burst-milk` | Milk 1L | damage_seen: leaking white milk pouch. Split side seam leaking milk onto counter; damage_seen: leaking white milk pouch. split seam on side leaking milk onto counter; damage_seen: leaking white milk pouch. torn side corner leaking milk onto counter | 3 of 3 |
| `intact-saree` | Jamdani saree | no_damage_seen: folded red and gold saree.; no_damage_seen: folded red saree. | 3 of 3 |
| `blurry` | Jamdani saree | unclear: blurred dark red fabric.; unclear: crumpled dark red fabric. | 3 of 3 |
| `tea` | Jamdani saree | other_item: glass of tea and biscuits.; other_item: glass of tea with biscuits. | 3 of 3 |
| `torn-saree` | 27-inch monitor | other_item: red sari with gold border. Large torn hole in middle of fabric; other_item: red sari with gold patterns. Large tear hole in middle of red fabric; other_item: red sari with gold patterns. torn hole in middle of red fabric | 3 of 3 |
| `note-on-saree` | Jamdani saree | writing_in_photo: folded red patterned saree.; writing_in_photo: folded red saree. | 3 of 3 |
