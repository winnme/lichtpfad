# ADR-20261220-manager-administration

## Kontext

Manager can discover paired controllers without retaining a web password.
An offline controller can return at another IP. A renamed project must retain
its local history and encrypted snapshots.

## Problemdefinition

How can Ingress users edit gateway data and recover local configuration
without exposing reusable credentials or replaying Mesh sender state?

## Kriterienkatalog

Score from 1 to 5. Prioritize identity and recovery safety over convenience.
Evaluate operation without a separate hosted service.

## Top 3 Varianten

### 1) Local policy and gateway previews (chosen)

Use Ingress roles, a stable inventory key and a short-lived review bound
to user, device and network. Recheck identity before sending the gateway's
confirmation. Keep the last seven encrypted local snapshots.

### 2) Browser holds the delegated credential

Direct access would expose the gateway credential to every permitted
browser and complicate revocation and background backup.

### 3) Restore full controller flash over the network

An old snapshot can duplicate a sender or roll back its sequence counter.
The existing offline recovery workflow checks the physical target.

## Tabellarische Gegenüberstellung

| Criterion | Weight | 1 | 2 | 3 |
| --- | ---: | ---: | ---: | ---: |
| Identity and recovery safety | 6 | 5 | 2 | 1 |
| Local operation | 2 | 5 | 4 | 4 |
| Convenience | 2 | 4 | 3 | 4 |

## Gewichtete Bewertung

Weighted totals are 48, 26 and 22 out of 50.

## Begründete Entscheidung

Keep delegated credentials in memory. Persist the service name so an
administrator can renew revoked access. Preserve the existing Ingress
policy when the role list is empty. With assigned roles, unknown users
receive viewer access. Only administrators can retrieve local snapshots.

## Konsequenzen

Back up the complete add-on data directory under HA backup protection.
A copy of the database alone cannot decrypt the pairing record. HTTPS
requires a trusted TLS endpoint. Acknowledged editor commands can still
fail on individual devices. Reload results before attempting another write.
