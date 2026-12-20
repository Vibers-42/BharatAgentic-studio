# Versions and sharing

An agent has one editable draft. Publishing checks the saved draft, stores it as a numbered copy that never changes, and makes that copy the published version. An optional note can be added. Editing the draft afterwards does not change what users get until the next publish.

Comparing two versions of the same agent shows blocks added, removed, or changed, setting by setting, and connections added or removed. Block positions on the canvas are ignored. In the panel, a version is compared with the published version, or with the previous version when that does not apply.

Rolling back publishes an older version again and copies it into the draft, after checking it is still valid. The full history is kept.

Each agent can have one active share link with a hard-to-guess address. Anyone with the link can ask questions without signing in and see answers with citations, but not the agent's settings or sources. Tools that change data are refused because a visitor cannot approve them. The embed snippet is a script tag that loads the widget for the same link on another website.

A share link answers with the published version, so unpublished draft edits stay private. If the agent was never published, it answers with the saved draft.

By default, a link allows 30 questions a minute. Past that limit, new questions get a "too many questions" reply saying how long to wait.
