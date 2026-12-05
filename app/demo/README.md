# Bundled demo

What a freshly deployed HomeSteps shows before anyone has used it. `app/shared/seed.py`
copies these records and files into storage once (local folder or the Cloud Storage
bucket), and never overwrites a record that is already there.

Everything here was made with the app itself on 5 Dec 2026, from the two files in
`Design/demomaterials/` (a drawing and a kitchen photo with no people in it):

- **Benni**, the guide: Google AI turned the drawing into a cartoon with seven gesture
  pictures and four movable limbs. Approved by an adult.
- **Two scans of the same kitchen photo**: one a child sent in ("What is in my kitchen?"),
  one an adult uploaded and confirmed (the stove was added by hand after the scan missed it).
- **"Get to know the kitchen"**, an introduction drafted from the child's photo, published.
- **"Stay safe near the stove"**, a keep-safe lesson drafted from the adult's own words:
  "I want my child to know they should not walk near the stove and should not touch
  anything on the stove." Published.
- The spoken lines for both lesson films, in the guide's Gemini voice.

To change the demo: use the app locally, copy the records and media you want from the
local data folder into this one, and raise `DEMO_MARKER` in `app/shared/seed.py` so that
services which already hold the old demo receive what is new. `SEED_DEMO=0` turns it off.
No keys, passcodes or anything a real child said belong here.
