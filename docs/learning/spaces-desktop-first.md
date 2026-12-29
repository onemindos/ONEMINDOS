<!-- SPDX-License-Identifier: Apache-2.0 -->
# Desktop first in the Spaces API

WO-100 and [D-041](../DECISIONS.md#d-041--the-desktop-is-built-from-spaces-and-kits) put a person's desktop ahead of the other Spaces. `GET /v1/me/spaces` presents Desktop first and selects it for a new person. Overview stays in the document for older gateway versions. The WO-100 menu hides it while it is unchanged. A new person gets no Home Space. They open Home in its own window.

A read does not write the layout. When an older document lacks Desktop, the gateway adds it to the response and keeps the person's active Space if they changed it. If there are ten saved Spaces, a slot can come from an unchanged, unpinned Home, System, Health or Apps starter. If every slot belongs to a layout the person kept or changed, all ten stay. A custom panel Space with the ID `desktop` keeps its ID and contents.

`PUT /v1/me/spaces` accepts Desktop-first and Overview-first documents. The gateway stores Overview first so older releases can read and save the document. The gateway checks the signed-in person's ETag against the projected document, then compares the database revision at save time. If two devices edit together, the later writer gets HTTP 412 and can reload. Display pins and classic desktop preferences stay person-specific. Window paths still identify inert dashboard routes.

The schema can represent forty windows per saved layout. New or modified layouts can contain up to eight windows. An existing larger layout stays complete when it keeps the same Space ID, layout ID and contents. The gateway retains it when another edit omits it. A conflicting new layout returns HTTP 422 without changing the document. The old gateway can read newly created layouts from this release. An older gateway that only understands eight windows still cannot read a document that already contained a larger layout.

The local compatibility replay wrote synthetic layouts through the new API, read and saved through historic gateway files, and read the same document again through the new API. It checked ordered Spaces, selected Space, saved layouts, all eight test windows, display pins and the classic desktop preference. The older sources were the pinned main commit `e0662cfb011f37163748abe223474f7b533b4354` and the build source for `0.1.20261226083120`, `46b7f61b67bddc902a4856ca1c37801e2cfbf596`.
