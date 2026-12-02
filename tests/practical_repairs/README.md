# Practical WordPress / WooCommerce drills

Run only on the existing disposable WordPress/PHP/MySQL fixtures. The focused
workflow defaults to all five selected tests and writes a sanitized JSON artifact.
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
