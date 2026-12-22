---
doc_id: DP-PAY-014
title: Contactless Payment and Authentication Policy
version: 2026
status: active
supersedes: DP-PAY-014 v2025
effective_date: 2026-01-01
classification: INTERNAL
jurisdiction: EU
owner: Head of Payments Compliance
allowed_roles: [employee, compliance, executive]
---
> FICTIONAL DOCUMENT. DemoPay is an invented company used only for testing.

# Contactless Payment and Authentication Policy (2026)

## 1. Purpose
This policy sets the rules DemoPay follows when a customer pays by tapping a card or phone. It explains when DemoPay asks the customer to prove their identity and when it may skip that step.

## 2. Scope
The policy applies to all cards, phone wallets and wearable devices issued by DemoPay in the European Union. It covers payments at staffed and unstaffed terminals. It does not cover online purchases, which are governed by policy DP-PAY-021.

## 3. Definitions
- **Strong customer authentication (SCA):** checking identity with two independent factors, such as a card and a PIN.
- **Contactless payment:** a payment made by holding a card or device near a terminal.
- **Exemption:** a case where the law allows SCA to be skipped.

## 4. Legal basis
This policy implements Article 97 of Directive (EU) 2015/2366 and Article 11 of Delegated Regulation (EU) 2018/389. ICT risk controls follow Regulation (EU) 2022/2554 (DORA).

## 5. Payment limits
### 5.1 Per-payment limit
DemoPay may skip SCA for a contactless payment of EUR 50 or less.

### 5.2 Cumulative limit
SCA is required once contactless payments made without SCA exceed EUR 150 in total since the last successful SCA.

### 5.3 Consecutive payment limit
SCA is also required after five consecutive contactless payments made without it. DemoPay applies both limits, although Article 11 allows either one.

### 5.4 Summary of limits
| Limit | DemoPay value | Legal ceiling |
| --- | --- | --- |
| Single payment | EUR 50 | EUR 50 |
| Total since last SCA | EUR 150 | EUR 150 |
| Payments since last SCA | 5 | 5 |

## 6. Exceptions
### 6.1 Transport fares and parking
At unattended terminals for transport fares or parking fees, DemoPay may skip SCA as allowed by Article 12 of Regulation 2018/389. The limits in section 5 do not apply to these payments.

### 6.2 Blocked or suspicious cards
No exemption applies to a card reported lost or stolen, or flagged for suspected fraud.

### 6.3 New devices
The first contactless payment from a newly added phone or wearable always requires SCA.

## 7. Phone wallets and wearables
Each phone wallet and wearable is counted separately from the physical card linked to the same account.

## 8. Fraud monitoring
Every transaction is scored in real time. A payment scored as high risk requires SCA even when it is below all limits in section 5.

## 9. Customer liability
Where a lost or stolen card is used without authorisation, the customer bears no more than EUR 50, except in the cases set out in Article 74 of Directive (EU) 2015/2366.

## 10. Records
Authentication logs are kept for five years.

## 11. Review
The Head of Payments Compliance reviews this policy every six months.

## 12. Changes from the 2025 version
Payment limits were raised to the legal ceilings. Wearables were added. Fraud review moved from daily to real time. Log retention rose from three to five years.
