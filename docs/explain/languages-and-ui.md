# Languages, read aloud and the tour

Choose English, Telugu or Hindi in the language switch. The app saves your choice in the browser and updates the page language for screen readers. Each language has text files under `web/src/i18n`. Screens ask for a label by key, such as `nav.chat`. If a translation is missing, the app tries English. If English is missing too, it shows the key.

Read aloud checks the letters in an answer. If at least 30% are Telugu letters or at least 30% are Devanagari letters, it uses the more common of those scripts to choose Telugu or Hindi. Otherwise it uses the supplied language, which defaults to English. It first looks for an Indian voice for that language on the device, then tries other voices for the same language. If none matches, it reports that a voice is unavailable.

The tour opens in the signed-in app until the browser remembers you finished or skipped it. Its five steps cover adding documents, generating an agent, asking a question, sharing a link and viewing analytics. Use Next or Back to move through the steps. To start again, open Settings and choose Replay the tour, or press the **?** button.

On a 360 px phone, page headings stack above their actions. Chat controls wrap onto new lines, and long citation filenames can break across lines. The landing page shows feature cards in one column.
