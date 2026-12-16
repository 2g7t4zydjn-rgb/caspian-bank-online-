# Bank logos

One file per bank, named after the bank id used in `backend/app/banks.py`:

    kapital.svg  abb.svg  respublika.svg  unibank.svg  rabitabank.svg  pasha.svg  yelo.svg

The UI shows only the logo. If a file is missing, a neutral name badge is shown instead, so a new bank never breaks the page.
To change a logo, replace the file and run `npm run build` again. Use SVG files with a `viewBox`; a test rejects files that
contain scripts, event handlers or external links. Bank logos are trademarks: use them with the bank's permission and
according to its brand guidelines.
