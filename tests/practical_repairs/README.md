# Practical WordPress / WooCommerce drills

Run only on the existing disposable WordPress/PHP/MySQL fixtures. The focused
workflow defaults to all seven selected tests and writes a sanitized JSON artifact.
No Oracle, production site, real payment/fulfillment provider, SMTP or AI is used.

Hello Dolly: two official git source revisions (1.6 and 1.7.2), complete two-file
package, real WordPress activation and CSS/header observation, separate preflight,
explicit approval, verified encrypted full-manifest backup, Linux atomic directory
exchange, independent verification and forced full-package rollback retaining a
newer post. The product PackageDirectoryAdapter and VerifiedPackageBackups are exercised
through CommonAutoFix and the package approval UI function. Execution remains
limited to authorized .test contexts; production activation is disabled. This is a package update/recovery drill, not a
claim that Hello Dolly 1.6 has a vulnerability or that WP-008's vulnerability
remediation is complete.

Contact Form 7: two additional complete-source package cases use official pinned
5.3.1 and 5.3.2 revisions. The author's advisory identifies the vulnerable/fixed
pair: https://contactform7.com/2020/12/17/contact-form-7-532/ . A benign filename
containing a tab checks the changed sanitizer through actual WordPress/PHP.
No upload, script payload or code-execution exploit is performed. The same
package engine, separate WordPress preflight, actual Streamlit approval component,
encrypted verified backup and forced rollback preserving a newer post are reused.
This is a historical isolated security regression profile, not a recommendation
to deploy these obsolete plugin versions or a claim that arbitrary customer
plugin configurations and upload execution have been validated.

WooCommerce: real synthetic WC orders and MySQL receipt table; source repair of
a deliberately duplicate-prone lab handler. A local HTTP fulfillment service
stores actual durable effects in SQLite. Stable idempotency keys and uncertain
request reconciliation are exercised across fresh PHP processes, lost ACK and
service restart. Separate actual WordPress preflight, explicit approval, verified
encrypted source backup, conditional application, independent effect/order checks,
forced source rollback and replay protection reuse existing components. This
validates only the explicitly defined local service contract, not external payment
or fulfillment integrations. Source rollback preserves service effects and orders;
it does not reverse a shipment/payment. The local service's key/payload conflict
check is not a general webhook authentication or replay defense.

Catalogue counts must not change solely because the runner exists. Inspect the
actual workflow outcome and retain every failed attempt before claiming results.
