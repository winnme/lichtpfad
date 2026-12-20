# ADR-20261220 – Remove Steinel account access from the gateway

## Context

The Manager downloads a Steinel backup and preserves the original bytes.
On a blank ESP the encrypted archive provides storage without enabling Mesh.
The previous firmware also contained a separate account client.

## Problem

The ESP must stop handling Steinel account passwords while a blank board
still needs a working route to commission an existing network.

## Criteria and alternatives

1. Remove the cloud client and retain local JSON commissioning temporarily.
2. Remove both clients and rely on archive storage alone.
3. Continue shipping both import paths.

Scores range from 1 to 5. Higher scores indicate a better fit.

| Criterion | Weight | Local file | Archive only | Both clients |
| --- | ---: | ---: | ---: | ---: |
| No gateway cloud access | 45% | 5 | 5 | 1 |
| Commissioning continuity | 35% | 5 | 1 | 5 |
| Small firmware | 20% | 3 | 5 | 1 |
| Weighted score | 100% | 4.6 | 3.6 | 2.4 |

## Decision

Choose local file commissioning for rc.6. Test the gateway sources and
every built OTA image for forbidden endpoints. Keep the existing empty
networks array for status clients. Preserve the administrator login,
GitHub update path and local firmware upload.

## Consequences

The original JSON contains network keys. Use the local upload only on a
trusted LAN. Retire this parser after a replacement can activate a validated
operating configuration and preserve sender continuity. Until then, a
portable archive alone cannot replace an encrypted offline NVS snapshot.
