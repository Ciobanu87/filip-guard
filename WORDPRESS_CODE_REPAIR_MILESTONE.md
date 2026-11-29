# Real WordPress code-repair integration — prepared for required CI

Three new tests reuse the existing real WordPress/MySQL laboratory and CommonAutoFix. A second disposable WordPress installation uses the same pinned core source and local PHP/runtime. Both sites reproduce the injected defect, and the candidate must pass on the separate preflight site before a target repair plan is approved.

WP-001 exercises an actual undefined plugin formatter during public page rendering. The candidate checks availability before invoking the optional formatter and preserves original content. A separate forced post-write failure verifies original plugin recovery and no duplicate application.

WP-014 exercises an actual REST route with an overly broad permission callback. Anonymous HTTP access must be denied after repair; independent WordPress-role checks require administrator access and reject editor/subscriber access. The route returns only a synthetic fixture value. Mail is disabled in injected fixture code.

Target changes are approved, encrypted/readback-verified, conditional single-file updates. HTTP/role checks independently verify application; original code is restored after forced failure. Private lab directories and .test origins remain mandatory. No code runs on a real customer site and no additional real provider is called.

Local syntax validation passed; actual PHP/WordPress/MySQL execution is pending CI. Neither scenario may be added to validated repair counts until these tests pass. Captured authored candidates are not fresh autonomous AI generation. This is a same-core/same-runtime synthetic preflight, not a full clone of an arbitrary customer's plugins/data/configuration.
