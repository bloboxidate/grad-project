#!/usr/bin/env python3
"""
GRC dataset fixer — Steps 2-7
Transforms polisync_sft.jsonl → grc_dataset_v4.jsonl
"""

import json
import sys
from collections import Counter
from copy import deepcopy

INPUT_PATH  = "C:/Users/Hosam/Desktop/Cyber Security/year 3/grad_project/datasets/dataset v3/polisync_sft.jsonl"
OUTPUT_PATH = "C:/Users/Hosam/Desktop/Cyber Security/year 3/grad_project/datasets/dataset v3/grc_dataset_v4.jsonl"

# ─────────────────────────────────────────────────────────────
# CONTROL KNOWLEDGE BASE  (all 78 unique IDs in the dataset)
# Format: description | gap_partial | gap_gap | rem_partial | rem_gap
# ─────────────────────────────────────────────────────────────
CONTROLS = {

    # ── NIST CSF 2.0 ───────────────────────────────────────────
    "PR.AA-03": {
        "description": "All users, services, and hardware are authenticated using strong mechanisms before being granted access to systems.",
        "gap_partial": "Authentication requirements exist at a high level but lack defined MFA mandates, service-account authentication standards, and hardware device certificates.",
        "gap_gap": "No authentication requirements are documented; MFA, service credentials, and hardware identity controls are entirely absent.",
        "rem_partial": "Define MFA requirements for all user and service accounts; specify hardware device authentication standards and approved credential types.",
        "rem_gap": "Develop an authentication policy mandating MFA for all privileged and remote access; extend to service accounts and hardware within 30 days.",
    },
    "DE.CM-01": {
        "description": "Network traffic and services are continuously monitored to detect anomalies, intrusions, and security-relevant events.",
        "gap_partial": "Monitoring is mentioned but lacks defined tooling, alert thresholds, log retention periods, and responsible operations team.",
        "gap_gap": "No network monitoring controls, tooling, or procedures are documented; anomaly detection capability is entirely absent.",
        "rem_partial": "Specify monitoring tooling, alert thresholds, retention periods (minimum 12 months), and assign a named operations team owner.",
        "rem_gap": "Deploy network monitoring capability (IDS/SIEM); define alert thresholds, escalation paths, and log retention within 30 days.",
    },
    "RS.MA-01": {
        "description": "The organisation activates and executes its documented incident response plan upon detection of a security incident.",
        "gap_partial": "An incident response plan exists but lacks defined activation criteria, severity classification, communication trees, and post-incident review process.",
        "gap_gap": "No incident response plan or execution procedure is documented; incident handling is entirely ad hoc.",
        "rem_partial": "Add activation criteria, severity tiers, communication escalation matrix, and mandatory post-incident review to the existing plan.",
        "rem_gap": "Develop, approve, and test an incident response plan covering detection, containment, eradication, recovery, and lessons learned within 30 days.",
    },
    "PR.DS-01": {
        "description": "Data at rest is protected using encryption and access controls to prevent unauthorised disclosure or tampering.",
        "gap_partial": "Data-at-rest protection is referenced but lacks approved algorithm list, key management procedures, and scope coverage for all data stores.",
        "gap_gap": "No encryption-at-rest requirements or key management procedures are documented; data stores are unprotected.",
        "rem_partial": "Define approved encryption algorithms (AES-256), key management lifecycle, and extend scope to cover all sensitive data repositories.",
        "rem_gap": "Mandate encryption at rest for all sensitive data stores; specify algorithms, key management, and assign an owner within 30 days.",
    },
    "PR.DS-02": {
        "description": "Data in transit is protected using strong encryption to prevent interception or unauthorised modification.",
        "gap_partial": "Transit encryption is referenced but lacks a minimum TLS version requirement, approved cipher suites, and coverage of internal service-to-service traffic.",
        "gap_gap": "No data-in-transit protection requirements are documented; no TLS standards or encryption mandates exist.",
        "rem_partial": "Specify minimum TLS 1.2 (prefer 1.3), approved cipher suites, and extend the requirement to internal east-west traffic.",
        "rem_gap": "Mandate TLS 1.2+ for all data in transit; define cipher standards and assign a network security owner within 30 days.",
    },
    "PR.IR-01": {
        "description": "Networks and computing environments are protected from unauthorised logical access through segmentation and access controls.",
        "gap_partial": "Network protection is mentioned but lacks defined segmentation zones, inter-zone ACL standards, and enforcement points.",
        "gap_gap": "No network segmentation, perimeter controls, or logical access restrictions are documented.",
        "rem_partial": "Define network zones (DMZ, PCI, corporate), document ACL standards, and assign a network owner for periodic firewall-rule review.",
        "rem_gap": "Implement network segmentation; document zone definitions, firewall policy, and access control rules within 30 days.",
    },
    "ID.AM-01": {
        "description": "A complete and current inventory of all hardware assets is maintained, reviewed, and reconciled regularly.",
        "gap_partial": "Hardware inventory is referenced but lacks defined discovery tooling, reconciliation frequency, and owner responsible for accuracy.",
        "gap_gap": "No hardware inventory process or tooling is documented; asset tracking capability is entirely absent.",
        "rem_partial": "Define automated discovery tooling, set quarterly reconciliation cadence, and assign an asset owner accountable for inventory accuracy.",
        "rem_gap": "Establish a hardware asset inventory process using discovery tooling; define scope, reconciliation frequency, and ownership within 30 days.",
    },
    "ID.AM-02": {
        "description": "A complete and current inventory of all software assets, including authorised applications and prohibited software, is maintained.",
        "gap_partial": "Software inventory is mentioned but lacks defined tooling, update frequency, unauthorised-software process, and responsible owner.",
        "gap_gap": "No software inventory process, tooling, or authorisation baseline is documented.",
        "rem_partial": "Define software discovery tooling, monthly reconciliation cadence, and an unauthorised-software removal procedure with assigned owner.",
        "rem_gap": "Implement a software asset inventory using ITAM or endpoint tooling; define authorised-software baseline and review cadence within 30 days.",
    },
    "ID.RA-01": {
        "description": "Vulnerabilities in organisational assets are identified, documented, and tracked through a formal vulnerability management process.",
        "gap_partial": "Vulnerability identification is referenced but lacks defined scan frequency, asset coverage scope, and SLA for remediation.",
        "gap_gap": "No vulnerability identification process, tooling, or tracking procedure is documented.",
        "rem_partial": "Define scan frequency (weekly internal, quarterly external), full asset coverage scope, and severity-based remediation SLAs.",
        "rem_gap": "Establish vulnerability scanning capability; define scan scope, frequency, severity classifications, and remediation SLAs within 30 days.",
    },
    "PR.AA-05": {
        "description": "Access permissions are granted on a least-privilege basis, limiting each user and service to the minimum rights required.",
        "gap_partial": "Least-privilege is referenced but lacks role definitions, segregation-of-duties rules, and a periodic access entitlement review schedule.",
        "gap_gap": "No least-privilege policy, role definitions, or entitlement review process is documented.",
        "rem_partial": "Define role-based permission sets, enforce segregation of duties for sensitive functions, and schedule semi-annual entitlement reviews.",
        "rem_gap": "Implement least-privilege access controls; define roles, remove standing privileged access, and schedule access reviews within 30 days.",
    },
    "PR.PS-02": {
        "description": "Software is kept current through a defined patch and lifecycle management process; unsupported software is removed or mitigated.",
        "gap_partial": "Software maintenance is referenced but lacks patch SLAs, end-of-life tracking, and a responsible patch-management owner.",
        "gap_gap": "No software maintenance, patching, or end-of-life management process is documented.",
        "rem_partial": "Define patch SLAs (critical ≤7 days, high ≤30 days), assign a patch-management owner, and establish an EOL tracking register.",
        "rem_gap": "Establish a software lifecycle and patch management programme; define SLAs, EOL process, and ownership within 30 days.",
    },
    "RC.RP-03": {
        "description": "The integrity of backups is verified through restoration testing before relying on them in recovery operations.",
        "gap_partial": "Backup procedures are referenced but lack defined restoration testing frequency, success criteria, and responsible owner.",
        "gap_gap": "No backup integrity verification or restoration testing process is documented.",
        "rem_partial": "Schedule quarterly restoration tests, define success criteria, document results, and assign an owner accountable for backup integrity.",
        "rem_gap": "Implement backup integrity testing; define test frequency, success criteria, and assign an owner within 30 days.",
    },
    "GV.RM-02": {
        "description": "The organisation formally defines and communicates its risk appetite and tolerance thresholds to guide risk-based decisions.",
        "gap_partial": "Risk appetite is mentioned at a high level but lacks quantified tolerance thresholds, board-approved statements, and linkage to operational risk decisions.",
        "gap_gap": "No risk appetite statement, tolerance thresholds, or approval process is documented.",
        "rem_partial": "Develop board-approved risk appetite statements with quantified thresholds and link them to operational risk acceptance decisions.",
        "rem_gap": "Define and obtain board approval for a risk appetite statement with measurable thresholds and operational guidance within 30 days.",
    },
    "GV.OC-01": {
        "description": "The organisation establishes and maintains an understanding of its mission, stakeholders, legal obligations, and operating context.",
        "gap_partial": "Organisational context is referenced but lacks a formal stakeholder register, regulatory obligation mapping, and periodic context review.",
        "gap_gap": "No organisational context assessment, stakeholder register, or regulatory obligation mapping is documented.",
        "rem_partial": "Document stakeholder map, regulatory obligation register, and schedule annual context reviews tied to the risk management cycle.",
        "rem_gap": "Conduct an organisational context assessment; document stakeholders, legal obligations, and review cadence within 30 days.",
    },
    "GV.SC-07": {
        "description": "Third-party suppliers are assessed for cybersecurity practices before engagement and monitored throughout the relationship.",
        "gap_partial": "Supplier security assessment is referenced but lacks defined assessment criteria, frequency, and a minimum security standard for suppliers.",
        "gap_gap": "No supplier security assessment process, criteria, or monitoring programme is documented.",
        "rem_partial": "Define supplier security assessment questionnaire, minimum security baseline, and annual reassessment schedule; track results in a supplier register.",
        "rem_gap": "Establish a supplier cybersecurity assessment programme; define criteria, onboarding gates, and ongoing monitoring within 30 days.",
    },

    # ── ISO 27001:2022 ──────────────────────────────────────────
    "A.5.1": {
        "description": "Management-approved information security policies are established, published, reviewed, and communicated to all personnel.",
        "gap_partial": "Policy documentation exists but lacks a defined review cycle, named policy owner, version control, and formal communication evidence.",
        "gap_gap": "No formal information security policy or governance framework is documented.",
        "rem_partial": "Define an annual review cycle, assign a named CISO/owner, implement version control, and document distribution records.",
        "rem_gap": "Draft and obtain management approval for an information security policy suite; assign an owner and publish to all staff within 30 days.",
    },
    "A.5.15": {
        "description": "Organisations shall define and implement access control policy governing access to information systems based on business and security requirements.",
        "gap_partial": "Access control policy exists but lacks role definitions, access request and approval workflows, and a formal periodic review schedule.",
        "gap_gap": "No access control policy, role definitions, or access management procedures are documented.",
        "rem_partial": "Define role-based access categories, formalise request-approve-provision-revoke workflows, and schedule semi-annual access reviews.",
        "rem_gap": "Develop an access control policy; define roles, least-privilege rules, and access review procedures within 30 days.",
    },
    "A.5.19": {
        "description": "Information security requirements are defined and agreed with suppliers before access to organisational assets is granted.",
        "gap_partial": "Supplier security is referenced but lacks defined contractual security clauses, assessment criteria, and periodic performance review.",
        "gap_gap": "No supplier information security requirements, contractual clauses, or assessment process is documented.",
        "rem_partial": "Include information security annexes in all supplier contracts, define assessment criteria, and schedule annual supplier reviews.",
        "rem_gap": "Establish supplier security requirements; create standard security contract clauses and a supplier assessment programme within 30 days.",
    },
    "A.5.23": {
        "description": "Information security requirements for cloud services are defined, agreed with providers, and monitored throughout the relationship.",
        "gap_partial": "Cloud security is referenced but lacks shared-responsibility mapping, approved cloud service register, and security review cadence.",
        "gap_gap": "No cloud security policy, shared-responsibility framework, or approved cloud service process is documented.",
        "rem_partial": "Document shared-responsibility matrices per cloud provider, maintain an approved cloud service register, and schedule annual security reviews.",
        "rem_gap": "Develop a cloud security policy; define shared responsibility, data classification requirements, and provider assessment within 30 days.",
    },
    "A.5.24": {
        "description": "The organisation plans and prepares for managing information security incidents through documented processes and trained personnel.",
        "gap_partial": "Incident management planning exists but lacks defined severity tiers, escalation procedures, communication templates, and exercise schedule.",
        "gap_gap": "No information security incident management plan, classification scheme, or response procedures are documented.",
        "rem_partial": "Define incident severity tiers, escalation contacts, communication templates, and schedule at least annual tabletop exercises.",
        "rem_gap": "Develop an information security incident management plan covering detection, triage, escalation, and post-incident review within 30 days.",
    },
    "A.5.30": {
        "description": "ICT systems supporting critical business processes are prepared for continuity through resilience planning and regular testing.",
        "gap_partial": "ICT continuity is referenced but lacks defined RTO/RPO targets, recovery procedures, and test frequency.",
        "gap_gap": "No ICT continuity plan, recovery targets, or resilience procedures are documented.",
        "rem_partial": "Define RTO/RPO for all critical systems, document recovery procedures, and schedule annual failover or restore tests.",
        "rem_gap": "Develop an ICT business continuity plan; define recovery targets, procedures, and test schedule within 30 days.",
    },
    "A.6.3": {
        "description": "Personnel receive appropriate information security awareness training and education relevant to their role and responsibilities.",
        "gap_partial": "Security awareness training is referenced but lacks defined curriculum, mandatory completion tracking, frequency, and role-based content.",
        "gap_gap": "No security awareness training programme, curriculum, or completion tracking is documented.",
        "rem_partial": "Define role-based training curriculum, mandate annual completion, implement a tracking mechanism, and include phishing simulation.",
        "rem_gap": "Implement a security awareness training programme; define curriculum, mandate annual completion, and track records within 30 days.",
    },
    "A.6.7": {
        "description": "Specific security measures are defined and communicated to personnel working remotely to protect information accessed outside organisational premises.",
        "gap_partial": "Remote working is referenced but lacks defined security requirements for remote devices, VPN mandates, and acceptable-use rules.",
        "gap_gap": "No remote working security policy, technical controls, or acceptable-use requirements are documented.",
        "rem_partial": "Define device security baseline (EDR, encryption), mandate VPN for all remote access, and document acceptable-use requirements.",
        "rem_gap": "Develop a remote working security policy; define device requirements, VPN mandates, and acceptable-use rules within 30 days.",
    },
    "A.8.2": {
        "description": "Privileged access rights are restricted, managed, and reviewed to prevent misuse and reduce exposure to insider threats.",
        "gap_partial": "Privileged access is referenced but lacks defined privileged account categories, PAM tooling requirements, and quarterly review schedule.",
        "gap_gap": "No privileged access management policy, account inventory, or review process is documented.",
        "rem_partial": "Define privileged account categories, implement PAM tooling or just-in-time access, and schedule quarterly privileged access reviews.",
        "rem_gap": "Establish a privileged access management programme; inventory privileged accounts, implement least-privilege, and schedule reviews within 30 days.",
    },
    "A.8.5": {
        "description": "Secure authentication mechanisms are implemented for all systems based on access restriction requirements and information classification.",
        "gap_partial": "Authentication requirements exist but lack defined MFA mandates for sensitive systems, approved credential standards, and session management rules.",
        "gap_gap": "No secure authentication standards, MFA requirements, or credential management procedures are documented.",
        "rem_partial": "Mandate MFA for privileged and remote access, define approved authentication protocols, and specify session timeout and lockout thresholds.",
        "rem_gap": "Develop a secure authentication standard; mandate MFA, define credential policies, and implement session controls within 30 days.",
    },
    "A.8.8": {
        "description": "Technical vulnerabilities in information systems are identified, evaluated, and remediated within defined timescales.",
        "gap_partial": "Vulnerability management is referenced but lacks defined scan frequency, severity-based remediation SLAs, and responsible team assignment.",
        "gap_gap": "No technical vulnerability management process, scanning programme, or remediation tracking is documented.",
        "rem_partial": "Define scan cadence (weekly internal, quarterly external), severity-based SLAs (critical ≤7 days), and assign a named vulnerability management owner.",
        "rem_gap": "Establish a technical vulnerability management programme; define scan scope, SLAs, and assign ownership within 30 days.",
    },
    "A.8.15": {
        "description": "Logs recording user activities, exceptions, and security events are produced, protected, and retained for defined periods.",
        "gap_partial": "Logging is referenced but lacks defined log scope, minimum retention period, integrity protection measures, and responsible owner.",
        "gap_gap": "No logging requirements, retention standards, or log management procedures are documented.",
        "rem_partial": "Define minimum log scope (authentication, privilege use, configuration change), set 12-month retention, and implement log integrity controls.",
        "rem_gap": "Develop a logging policy; define mandatory log types, minimum 12-month retention, and centralised log management within 30 days.",
    },
    "A.8.16": {
        "description": "Networks, systems, and applications are monitored to detect anomalous behaviour and potential security events.",
        "gap_partial": "Monitoring is referenced but lacks defined baselines, alert thresholds, detection use cases, and escalation procedures.",
        "gap_gap": "No security monitoring programme, tooling, or detection procedures are documented.",
        "rem_partial": "Define monitoring use cases (login anomalies, privilege escalation, data exfiltration), set alert thresholds, and establish escalation procedures.",
        "rem_gap": "Deploy a security monitoring capability; define use cases, alert thresholds, and escalation paths within 30 days.",
    },
    "A.8.24": {
        "description": "Cryptographic controls are applied to protect information in accordance with an approved cryptographic policy and key management procedures.",
        "gap_partial": "Cryptographic use is referenced but lacks an approved algorithm list, key lifecycle management procedures, and prohibited algorithm ban.",
        "gap_gap": "No cryptographic policy, approved algorithm list, or key management procedures are documented.",
        "rem_partial": "Define approved algorithms (AES-256, RSA-2048+, SHA-256+), prohibit deprecated ciphers, and document key generation, rotation, and destruction lifecycle.",
        "rem_gap": "Develop a cryptographic policy; define approved algorithms, key management lifecycle, and prohibited cipher list within 30 days.",
    },
    "A.8.32": {
        "description": "Changes to information systems are controlled through a formal change management process including impact assessment and approval.",
        "gap_partial": "Change management is referenced but lacks defined change categories, mandatory impact assessment, approval authority levels, and rollback procedures.",
        "gap_gap": "No change management process, approval workflow, or rollback procedures are documented.",
        "rem_partial": "Define change categories (standard/normal/emergency), mandatory impact and security assessment, approval tiers, and rollback requirements.",
        "rem_gap": "Establish a formal change management process; define categories, approval workflow, and rollback procedures within 30 days.",
    },

    # ── PCI DSS v4.0 ────────────────────────────────────────────
    "Req 1.2.1": {
        "description": "Network security controls are configured to restrict inbound and outbound traffic to only that which is necessary for the CDE.",
        "gap_partial": "Firewall rules exist but lack documented business justification, prohibited services list, and semi-annual rule-set review.",
        "gap_gap": "No network security control configuration standards, firewall policy, or traffic restriction rules are documented.",
        "rem_partial": "Document business justification for all inbound/outbound rules, define prohibited services, and schedule semi-annual firewall rule reviews.",
        "rem_gap": "Implement network security controls; document firewall policy, restrict CDE traffic to necessary flows, and assign an owner within 30 days.",
    },
    "Req 2.2.1": {
        "description": "All system components are configured and hardened according to approved configuration standards before deployment.",
        "gap_partial": "Configuration standards exist but lack CIS/vendor baseline mappings, automated compliance scanning, and exception management procedures.",
        "gap_gap": "No secure configuration standards, hardening baselines, or compliance checking process is documented.",
        "rem_partial": "Map standards to CIS Benchmarks or vendor guidance, implement automated configuration compliance scanning, and define exception handling.",
        "rem_gap": "Develop system hardening standards aligned to CIS Benchmarks; implement automated compliance scanning and define exception procedures within 30 days.",
    },
    "Req 3.5.1": {
        "description": "Primary Account Numbers stored in the CDE are protected using strong cryptography with associated key management procedures.",
        "gap_partial": "PAN encryption is referenced but lacks approved algorithm specification, key management lifecycle, and scope coverage for all storage locations.",
        "gap_gap": "No PAN encryption requirements, approved algorithms, or key management procedures are documented.",
        "rem_partial": "Specify AES-256 or equivalent for PAN storage, document key generation/rotation/destruction lifecycle, and audit all PAN storage locations.",
        "rem_gap": "Implement strong cryptography for all PAN storage using AES-256; document key management and inventory all storage locations within 30 days.",
    },
    "Req 4.2.1": {
        "description": "Strong cryptography is used to protect PAN during transmission over open, public networks.",
        "gap_partial": "Transit encryption is referenced but lacks minimum TLS version, approved cipher suites, and coverage of all PAN transmission paths.",
        "gap_gap": "No PAN-in-transit encryption requirements, TLS standards, or transmission path inventory is documented.",
        "rem_partial": "Mandate TLS 1.2+ for all PAN transmissions, define approved cipher suites, and inventory all external PAN transmission paths.",
        "rem_gap": "Mandate strong cryptography (TLS 1.2+) for all PAN in transit; define cipher standards and document all transmission paths within 30 days.",
    },
    "Req 5.2.1": {
        "description": "Anti-malware software is deployed on all system components susceptible to malware and is kept current.",
        "gap_partial": "Anti-malware deployment is referenced but lacks defined signature update frequency, coverage scope, and exclusion justification process.",
        "gap_gap": "No anti-malware deployment standards, coverage requirements, or update procedures are documented.",
        "rem_partial": "Define signature update frequency (daily), full scope coverage, and a formal exception and exclusion justification process.",
        "rem_gap": "Deploy anti-malware on all in-scope systems; define update frequency, coverage scope, and assign an owner within 30 days.",
    },
    "Req 6.3.1": {
        "description": "Security vulnerabilities are identified in all system components and remediated within defined risk-based timescales.",
        "gap_partial": "Vulnerability management is referenced but lacks defined scan frequency, severity-tiered SLAs, and responsible team assignment.",
        "gap_gap": "No vulnerability identification, tracking, or remediation process is documented for in-scope systems.",
        "rem_partial": "Define scan frequency (at least quarterly), critical/high/medium SLAs, and assign a named vulnerability management owner.",
        "rem_gap": "Implement a vulnerability management programme; define scan scope, severity-based SLAs, and assign ownership within 30 days.",
    },
    "Req 7.2.4": {
        "description": "User accounts and related access rights are reviewed at least every six months to confirm appropriate access and remove unnecessary rights.",
        "gap_partial": "Access review is referenced but lacks defined review frequency, scope, approval workflow, and remediation tracking for excess rights.",
        "gap_gap": "No periodic user access review process, schedule, or approval procedure is documented.",
        "rem_partial": "Schedule formal access reviews every six months, define reviewer roles, document approval and excess-rights remediation tracking.",
        "rem_gap": "Implement a semi-annual user access review programme; define scope, reviewer responsibilities, and remediation tracking within 30 days.",
    },
    "Req 8.3.1": {
        "description": "Multi-factor authentication is implemented for all non-console access to the CDE and for all remote access to the network.",
        "gap_partial": "MFA is referenced but lacks defined scope (which systems/roles), approved authentication factors, and exception management process.",
        "gap_gap": "No MFA requirements, approved factors, or remote access authentication standards are documented.",
        "rem_partial": "Define MFA scope (all CDE and remote access), approved factors (TOTP, hardware token), and exceptions with compensating controls.",
        "rem_gap": "Implement MFA for all CDE and remote access; define approved factors and assign an owner to enforce compliance within 30 days.",
    },
    "Req 9.4.1": {
        "description": "Physical security controls restrict access to sensitive areas such as the CDE to only authorised personnel.",
        "gap_partial": "Physical access controls are referenced but lack defined sensitive area classifications, visitor management procedures, and access log review schedule.",
        "gap_gap": "No physical access control standards, sensitive area definitions, or visitor management procedures are documented.",
        "rem_partial": "Define sensitive area classifications, implement badge or biometric access, establish visitor management procedures, and review access logs quarterly.",
        "rem_gap": "Implement physical access controls for all CDE areas; define classifications, access restrictions, and visitor procedures within 30 days.",
    },
    "Req 10.4.1": {
        "description": "Audit logs from all CDE system components are reviewed daily and anomalies are investigated.",
        "gap_partial": "Log review is referenced but lacks defined daily review procedures, automated alerting, anomaly investigation workflow, and retention standard.",
        "gap_gap": "No audit log review process, automated alerting, or anomaly investigation procedures are documented.",
        "rem_partial": "Define daily log review procedures, implement automated alerting for key events, and document anomaly investigation and escalation workflows.",
        "rem_gap": "Implement automated log review with daily alerting; define review procedures, investigation workflows, and 12-month retention within 30 days.",
    },
    "Req 11.3.1": {
        "description": "External vulnerability scans of the CDE are conducted at least quarterly by a PCI SSC-approved scanning vendor.",
        "gap_partial": "External scanning is referenced but lacks approved ASV vendor designation, quarterly schedule, passing scan threshold, and remediation process.",
        "gap_gap": "No external vulnerability scanning programme, ASV engagement, or quarterly schedule is documented.",
        "rem_partial": "Engage a PCI SSC-approved ASV, schedule quarterly scans, define passing criteria, and document remediation workflow for identified vulnerabilities.",
        "rem_gap": "Engage an ASV and schedule quarterly external scans; define passing threshold and remediation SLAs within 30 days.",
    },
    "Req 12.3.1": {
        "description": "Targeted risk analyses are performed for all PCI DSS requirements that provide flexibility in implementation frequency.",
        "gap_partial": "Risk analysis is referenced but lacks a defined methodology, documentation standard, review frequency, and linkage to flexible PCI controls.",
        "gap_gap": "No targeted risk analysis methodology, documentation template, or process for flexible PCI controls is defined.",
        "rem_partial": "Define a risk analysis methodology, document template, and schedule reviews for all flexible PCI DSS requirements at least annually.",
        "rem_gap": "Develop a targeted risk analysis programme; define methodology, documentation standard, and schedule annual reviews within 30 days.",
    },
    "Req 12.6.1": {
        "description": "A formal security awareness programme ensures all personnel understand their security responsibilities and recognise threats.",
        "gap_partial": "Awareness training is referenced but lacks defined curriculum, mandatory completion tracking, annual refresh schedule, and phishing simulation.",
        "gap_gap": "No security awareness training programme, curriculum, or completion tracking is documented.",
        "rem_partial": "Define annual curriculum including phishing, social engineering, and PCI obligations; implement completion tracking and include new-hire onboarding.",
        "rem_gap": "Implement a security awareness training programme; define curriculum, mandate annual completion, and track records within 30 days.",
    },
    "Req 12.8.1": {
        "description": "A formal programme manages the security posture of third-party service providers that handle or could affect the CDE.",
        "gap_partial": "Third-party management is referenced but lacks a maintained TPSP list, contractual security obligations, and annual compliance confirmation process.",
        "gap_gap": "No third-party service provider management programme, TPSP register, or contractual security requirements are documented.",
        "rem_partial": "Maintain a TPSP register, include PCI DSS security obligations in contracts, and obtain annual written compliance confirmation from all TPSPs.",
        "rem_gap": "Establish a TPSP management programme; register all providers, define contractual security obligations, and schedule annual reviews within 30 days.",
    },
    "Req 12.10.1": {
        "description": "An incident response plan is documented, tested annually, and ready for immediate activation upon detection of a CDE security breach.",
        "gap_partial": "An incident response plan exists but lacks defined activation criteria, PCI-breach notification timelines, communication templates, and annual test evidence.",
        "gap_gap": "No incident response plan, activation procedure, or breach notification process is documented.",
        "rem_partial": "Add PCI breach notification timelines (72 hours to card brands), communication templates, designated roles, and schedule annual tabletop exercises.",
        "rem_gap": "Develop and test a PCI incident response plan; cover detection, containment, notification timelines, and recovery within 30 days.",
    },

    # ── SOC 2 (TSC 2017) ────────────────────────────────────────
    "CC1.4": {
        "description": "The organisation demonstrates commitment to hiring, developing, and retaining competent individuals aligned to its control objectives.",
        "gap_partial": "Competency requirements are referenced but lack defined role-specific security competencies, performance review linkage, and training plans.",
        "gap_gap": "No documented competency requirements, security role definitions, or training programme linked to control objectives.",
        "rem_partial": "Define security competency requirements per role, link to performance reviews, and establish a training plan with completion tracking.",
        "rem_gap": "Document security competency requirements for all relevant roles; establish training plans and performance linkage within 30 days.",
    },
    "CC2.1": {
        "description": "The organisation obtains and uses quality information to support the functioning of internal controls.",
        "gap_partial": "Information quality processes are referenced but lack defined data sources, accuracy validation procedures, and reporting cadence.",
        "gap_gap": "No quality information framework, data validation processes, or internal control reporting structure is documented.",
        "rem_partial": "Define authoritative data sources, implement accuracy validation checkpoints, and establish regular control-effectiveness reporting cycles.",
        "rem_gap": "Establish a quality information framework for internal controls; define data sources, validation, and reporting cadence within 30 days.",
    },
    "CC3.1": {
        "description": "The organisation specifies risk-assessment objectives to support the identification and assessment of risks to achieving control objectives.",
        "gap_partial": "Risk objectives are mentioned but lack measurable criteria, linkage to control objectives, and documented risk tolerance thresholds.",
        "gap_gap": "No formal risk-assessment objectives, risk appetite statement, or control-objective linkage is documented.",
        "rem_partial": "Define measurable risk objectives with tolerance thresholds and map them explicitly to SOC 2 control objective areas.",
        "rem_gap": "Document risk-assessment objectives linked to control objectives; define tolerance thresholds and obtain management approval within 30 days.",
    },
    "CC3.2": {
        "description": "The organisation identifies and analyses risks that could prevent achievement of service commitments and system requirements.",
        "gap_partial": "Risk identification is referenced but lacks a formal risk register, defined likelihood/impact methodology, and periodic review schedule.",
        "gap_gap": "No risk identification and analysis process, risk register, or methodology is documented.",
        "rem_partial": "Maintain a risk register with likelihood/impact scoring, assign risk owners, and schedule quarterly review and board-level reporting.",
        "rem_gap": "Implement a risk identification and analysis programme; create a risk register with owners and schedule quarterly reviews within 30 days.",
    },
    "CC5.1": {
        "description": "Control activities are designed and implemented to mitigate risks to the achievement of control objectives to acceptable levels.",
        "gap_partial": "Control activities are described but lack mapping to specific risks, design rationale, and effectiveness monitoring procedures.",
        "gap_gap": "No formal control activity design documentation, risk linkage, or effectiveness assessment is present.",
        "rem_partial": "Map each control activity to specific risks, document design rationale and operating effectiveness tests, and schedule annual control reviews.",
        "rem_gap": "Document control activity design for each risk; map controls to objectives and implement effectiveness monitoring within 30 days.",
    },
    "CC6.1": {
        "description": "Logical and physical access to systems, data, and facilities is restricted to authorised users and managed through a defined access control process.",
        "gap_partial": "Access controls are referenced but lack formal user registration procedures, access provisioning approval workflow, and periodic access reviews.",
        "gap_gap": "No logical and physical access control procedures, approval workflow, or periodic review process is documented.",
        "rem_partial": "Formalise user registration, implement approval-based provisioning, and schedule semi-annual access reviews covering all systems.",
        "rem_gap": "Implement access control procedures for all systems; define provisioning workflows, approval authority, and review schedule within 30 days.",
    },
    "CC6.2": {
        "description": "New user access is provisioned through a formal request, approval, and assignment process that enforces least privilege.",
        "gap_partial": "User provisioning is referenced but lacks a formalised request form, multi-level approval workflow, and provisioning SLA.",
        "gap_gap": "No formal new-user provisioning process, approval workflow, or least-privilege enforcement is documented.",
        "rem_partial": "Implement a provisioning request form, define multi-level approval based on access sensitivity, and enforce least-privilege role assignment.",
        "rem_gap": "Establish a user provisioning process; define request forms, approval workflows, and least-privilege assignment within 30 days.",
    },
    "CC6.3": {
        "description": "Role-based access rights are assigned to users and reviewed periodically to confirm appropriateness and detect excess permissions.",
        "gap_partial": "Role-based access is referenced but lacks defined role taxonomy, recertification schedule, and process for revoking excess rights.",
        "gap_gap": "No role-based access model, role definitions, or periodic recertification process is documented.",
        "rem_partial": "Define a role taxonomy, mandate semi-annual recertification, and implement a remediation workflow for excess or inappropriate access.",
        "rem_gap": "Develop a role-based access control model; define roles, implement recertification, and assign an owner within 30 days.",
    },
    "CC6.6": {
        "description": "Logical access to systems is restricted to authorised users and managed through authentication and session control mechanisms.",
        "gap_partial": "Logical access restrictions are referenced but lack defined session timeout, account lockout thresholds, and dormant account deprovisioning.",
        "gap_gap": "No logical access restrictions, authentication standards, or session management controls are documented.",
        "rem_partial": "Define session timeout (≤15 min idle), account lockout after failed attempts, and dormant account deprovisioning within 90 days.",
        "rem_gap": "Implement logical access controls; define authentication standards, session management, and account lifecycle procedures within 30 days.",
    },
    "CC6.7": {
        "description": "Data in transit is protected from unauthorised access through encryption of transmission channels.",
        "gap_partial": "Transit encryption is referenced but lacks minimum TLS version, approved cipher suites, and coverage of all data transmission paths.",
        "gap_gap": "No encryption standards for data in transit, TLS version requirements, or transmission path inventory is documented.",
        "rem_partial": "Mandate TLS 1.2+, define approved cipher suites, and inventory all transmission paths including internal service-to-service communications.",
        "rem_gap": "Mandate encryption for all data in transit; specify TLS standards and inventory transmission paths within 30 days.",
    },
    "CC6.8": {
        "description": "Controls prevent or detect the introduction and execution of malicious software within the IT environment.",
        "gap_partial": "Anti-malware controls are referenced but lack defined tooling, signature update frequency, scope coverage, and detection alert procedures.",
        "gap_gap": "No malware prevention or detection controls, tooling standards, or response procedures are documented.",
        "rem_partial": "Define endpoint protection tooling, mandate daily signature updates, specify full scope coverage, and document alert triage procedures.",
        "rem_gap": "Deploy endpoint protection controls; mandate anti-malware on all systems, define update frequency and response procedures within 30 days.",
    },
    "CC7.1": {
        "description": "Vulnerabilities in system components are detected through monitoring, scanning, and threat intelligence and addressed within defined SLAs.",
        "gap_partial": "Vulnerability detection is referenced but lacks defined scan frequency, threat intelligence feeds, and severity-based remediation SLAs.",
        "gap_gap": "No vulnerability detection programme, scanning capability, or remediation tracking is documented.",
        "rem_partial": "Define scan frequency, integrate threat intelligence sources, and establish critical/high/medium remediation SLAs with tracking.",
        "rem_gap": "Implement vulnerability detection using scanning and threat intelligence; define SLAs and assign ownership within 30 days.",
    },
    "CC7.2": {
        "description": "System components are monitored to detect anomalies that may indicate a security incident or control failure.",
        "gap_partial": "System monitoring is referenced but lacks defined baselines, detection logic, alert thresholds, and escalation procedures.",
        "gap_gap": "No system monitoring capability, detection baselines, or anomaly alerting is documented.",
        "rem_partial": "Define system baselines, implement anomaly detection rules, set alert thresholds, and document escalation procedures for security events.",
        "rem_gap": "Deploy system monitoring (SIEM/EDR); define baselines, detection rules, and escalation procedures within 30 days.",
    },
    "CC7.4": {
        "description": "Incident response procedures are documented, roles are assigned, and incidents are contained, remediated, and reviewed.",
        "gap_partial": "Incident response procedures exist but lack defined roles, containment playbooks, communication timelines, and post-incident review requirements.",
        "gap_gap": "No incident response procedures, role assignments, or containment playbooks are documented.",
        "rem_partial": "Define incident response roles, create playbooks for top incident types, set communication timelines, and mandate post-incident review.",
        "rem_gap": "Document incident response procedures with role assignments, containment playbooks, and communication requirements within 30 days.",
    },
    "CC8.1": {
        "description": "Changes to IT infrastructure and applications are authorised through a formal change management process with documented approval.",
        "gap_partial": "Change management is referenced but lacks change categories, mandatory security impact assessment, approval authority matrix, and rollback procedures.",
        "gap_gap": "No formal change management process, approval workflow, or rollback procedures are documented.",
        "rem_partial": "Define change categories (standard/normal/emergency), mandate security impact assessment, specify approval tiers, and document rollback requirements.",
        "rem_gap": "Establish a formal change management process; define categories, approval workflows, and rollback procedures within 30 days.",
    },
    "CC9.2": {
        "description": "Vendors and business partners are assessed and monitored to ensure they meet the organisation's security and risk requirements.",
        "gap_partial": "Vendor risk management is referenced but lacks defined assessment criteria, onboarding security gates, and periodic reassessment schedule.",
        "gap_gap": "No vendor risk management programme, assessment criteria, or contractual security requirements are documented.",
        "rem_partial": "Define vendor assessment questionnaire and minimum security baseline, implement onboarding security gates, and schedule annual reassessments.",
        "rem_gap": "Establish a vendor risk management programme; define assessment criteria, contractual obligations, and monitoring schedule within 30 days.",
    },
    "A1.2": {
        "description": "Environmental protections and backup procedures ensure the availability of systems and data in the event of disruption.",
        "gap_partial": "Availability controls are referenced but lack defined RTO/RPO, environmental monitoring thresholds, and backup restoration test schedule.",
        "gap_gap": "No availability controls, backup procedures, environmental protections, or recovery targets are documented.",
        "rem_partial": "Define RTO/RPO for critical systems, specify environmental monitoring thresholds, and schedule quarterly backup restoration tests.",
        "rem_gap": "Implement availability controls; define recovery targets, backup procedures, environmental protections, and test schedule within 30 days.",
    },

    # ── COBIT 2019 ──────────────────────────────────────────────
    "APO01.01": {
        "description": "The IT management framework is defined and maintained to guide the governance and management of enterprise IT.",
        "gap_partial": "The IT management framework is referenced but lacks defined governance structures, RACI matrices, and periodic review procedures.",
        "gap_gap": "No IT management framework, governance structures, or policy hierarchy is documented.",
        "rem_partial": "Document governance structures, define RACI for key IT processes, and schedule annual framework review aligned to strategy.",
        "rem_gap": "Establish an IT management framework; define governance structures, policies, and RACI assignments within 30 days.",
    },
    "APO03.01": {
        "description": "Enterprise architecture is defined, maintained, and used to guide IT investment and operational decisions.",
        "gap_partial": "Architecture is referenced but lacks current architecture diagrams, technology standards, and a change impact review process.",
        "gap_gap": "No enterprise architecture documentation, technology standards, or architecture review process is present.",
        "rem_partial": "Maintain current architecture diagrams, define technology standards, and establish an architecture review board for significant changes.",
        "rem_gap": "Develop and publish enterprise architecture documentation; define standards and establish a review process within 30 days.",
    },
    "APO04.01": {
        "description": "Innovation opportunities related to IT are identified, evaluated, and pursued in a structured manner.",
        "gap_partial": "Innovation processes are referenced but lack formal evaluation criteria, investment thresholds, and a governance approval mechanism.",
        "gap_gap": "No structured innovation management process, evaluation framework, or governance mechanism is documented.",
        "rem_partial": "Define innovation evaluation criteria, establish investment thresholds, and implement a governance approval mechanism for new IT initiatives.",
        "rem_gap": "Establish a structured innovation management process; define evaluation criteria and governance mechanisms within 30 days.",
    },
    "APO12.01": {
        "description": "IT-related risks are identified, analysed, and managed through a continuous enterprise risk management process.",
        "gap_partial": "Risk management is referenced but lacks a formal risk register, likelihood/impact scoring methodology, and scheduled risk review cycle.",
        "gap_gap": "No IT risk management process, risk register, or risk scoring methodology is documented.",
        "rem_partial": "Implement a risk register with defined likelihood/impact scores, assign risk owners, and schedule quarterly risk reviews.",
        "rem_gap": "Establish an IT risk management programme; create a risk register, define methodology, and schedule quarterly reviews within 30 days.",
    },
    "APO13.01": {
        "description": "An information security management system is defined, maintained, and aligned to enterprise risk and business objectives.",
        "gap_partial": "Information security management is referenced but lacks defined ISMS scope, policy hierarchy, and management review schedule.",
        "gap_gap": "No ISMS definition, scope, policy hierarchy, or management review process is documented.",
        "rem_partial": "Define ISMS scope and boundary, establish a policy hierarchy, and schedule management reviews at least annually.",
        "rem_gap": "Establish an ISMS; define scope, policy framework, and management review schedule within 30 days.",
    },
    "APO14.01": {
        "description": "Data is managed throughout its lifecycle according to defined classification, retention, and protection policies.",
        "gap_partial": "Data management is referenced but lacks defined data classification scheme, retention schedules, and data owner assignments.",
        "gap_gap": "No data management policy, classification scheme, or lifecycle procedures are documented.",
        "rem_partial": "Define data classification tiers, assign data owners, document retention schedules, and implement classification-based handling requirements.",
        "rem_gap": "Develop a data management policy; define classification, retention, and lifecycle procedures within 30 days.",
    },
    "BAI03.01": {
        "description": "IT solutions are identified, designed, built, and acquired using a structured development and acquisition methodology.",
        "gap_partial": "Solution development is referenced but lacks a formal SDLC, security integration requirements, and quality gate criteria.",
        "gap_gap": "No structured development methodology, SDLC, or acquisition framework is documented.",
        "rem_partial": "Define a formal SDLC with security integration at each phase, document quality gates, and require security review before release.",
        "rem_gap": "Implement a structured SDLC; integrate security reviews at design, development, and release gates within 30 days.",
    },
    "BAI06.01": {
        "description": "IT changes are managed through a formal process covering request, impact assessment, authorisation, and implementation.",
        "gap_partial": "IT change management is referenced but lacks defined change categories, mandatory impact assessment, and emergency change procedures.",
        "gap_gap": "No IT change management process, approval workflow, or change categorisation is documented.",
        "rem_partial": "Define change categories (standard/normal/emergency), mandate security impact assessment, and document emergency change authorisation procedures.",
        "rem_gap": "Establish an IT change management process; define categories, approval workflow, and emergency procedures within 30 days.",
    },
    "DSS01.01": {
        "description": "IT operations are executed in a controlled, repeatable manner with defined procedures, monitoring, and incident handling.",
        "gap_partial": "Operations management is referenced but lacks defined runbooks, performance baselines, on-call escalation procedures, and incident ticket tracking.",
        "gap_gap": "No IT operations management procedures, runbooks, or performance monitoring standards are documented.",
        "rem_partial": "Define operational runbooks, set performance baselines, document on-call escalation procedures, and implement incident ticket tracking.",
        "rem_gap": "Establish IT operations management procedures; define runbooks, baselines, and escalation paths within 30 days.",
    },
    "DSS05.01": {
        "description": "IT security services protect information assets through defined controls, monitoring, and response capabilities.",
        "gap_partial": "Security services are referenced but lack defined service scope, monitoring SLAs, incident escalation paths, and performance metrics.",
        "gap_gap": "No IT security service definitions, scope, monitoring capabilities, or response procedures are documented.",
        "rem_partial": "Define security service scope and SLAs, establish monitoring capabilities, and document escalation paths and performance metrics.",
        "rem_gap": "Define IT security services; scope coverage, monitoring requirements, and response procedures within 30 days.",
    },
    "DSS06.01": {
        "description": "IT service management processes are defined, measured, and continuously improved to meet business service level requirements.",
        "gap_partial": "IT service management is referenced but lacks defined SLAs, service catalogue, measurement framework, and improvement cycle.",
        "gap_gap": "No IT service management framework, SLAs, or continuous improvement process is documented.",
        "rem_partial": "Define a service catalogue with measurable SLAs, implement performance dashboards, and establish a continuous improvement review cycle.",
        "rem_gap": "Implement an IT service management framework; define SLAs, service catalogue, and improvement process within 30 days.",
    },
    "EDM01.01": {
        "description": "The governance framework for enterprise IT is evaluated, directed, and monitored to ensure alignment with enterprise objectives.",
        "gap_partial": "IT governance is referenced but lacks defined governance body charter, decision rights, and KPI reporting structure.",
        "gap_gap": "No IT governance framework, oversight body, or evaluation process is documented.",
        "rem_partial": "Document governance body charter, define decision rights and escalation paths, and implement KPI reporting for governance effectiveness.",
        "rem_gap": "Establish an IT governance framework; define oversight body, decision rights, and reporting structure within 30 days.",
    },
    "EDM02.01": {
        "description": "The value delivery from IT investments and services is evaluated, directed, and monitored to ensure intended benefits are realised.",
        "gap_partial": "Benefits delivery is referenced but lacks defined benefit metrics, investment tracking, and management review of realised versus projected value.",
        "gap_gap": "No benefits realisation framework, investment tracking, or value management process is documented.",
        "rem_partial": "Define benefit metrics for IT investments, implement tracking dashboards, and schedule quarterly management reviews of delivered value.",
        "rem_gap": "Establish a benefits realisation framework; define metrics, tracking mechanisms, and review schedule within 30 days.",
    },
    "MEA01.01": {
        "description": "IT performance is monitored against defined objectives using measurable targets and management reporting.",
        "gap_partial": "Performance monitoring is referenced but lacks defined KPIs, measurement baselines, reporting frequency, and management escalation thresholds.",
        "gap_gap": "No IT performance monitoring framework, KPIs, or management reporting process is documented.",
        "rem_partial": "Define IT KPIs aligned to business objectives, set baselines, implement dashboards, and establish monthly management reporting.",
        "rem_gap": "Implement an IT performance monitoring framework; define KPIs, baselines, and reporting cadence within 30 days.",
    },
    "MEA02.01": {
        "description": "Internal controls are evaluated, assessed, and continuously improved to ensure they operate effectively.",
        "gap_partial": "Internal control management is referenced but lacks a defined control assessment schedule, maturity methodology, and improvement tracking.",
        "gap_gap": "No internal control evaluation framework, assessment process, or improvement tracking is documented.",
        "rem_partial": "Define a control assessment schedule, implement a maturity model, and track improvement actions with assigned owners and due dates.",
        "rem_gap": "Establish an internal control management programme; define assessment methodology, schedule, and improvement tracking within 30 days.",
    },
    "MEA03.01": {
        "description": "Compliance with external legal, regulatory, and contractual requirements is monitored and reported to management.",
        "gap_partial": "Compliance monitoring is referenced but lacks a regulatory obligation register, compliance calendar, and management reporting structure.",
        "gap_gap": "No external compliance monitoring programme, regulatory register, or reporting process is documented.",
        "rem_partial": "Maintain a regulatory obligation register, implement a compliance calendar with review milestones, and report compliance status to management quarterly.",
        "rem_gap": "Establish a compliance monitoring programme; build a regulatory register and implement management reporting within 30 days.",
    },
}

# ─────────────────────────────────────────────────────────────
# BOILERPLATE DETECTION
# ─────────────────────────────────────────────────────────────
BOILERPLATE_GAP_SIGNALS = [
    "does not specify frequency, owner, or evidence retention",
    "but does not specify frequency",
    "does not explicitly mandate",
    "Critical exposure: control not evidenced for",
    "The policy references",
    "The policy does not",
]

BOILERPLATE_REM_SIGNALS = [
    "define owner, cadence, and required evidence artefacts; tie into the GRC register",
    "Draft and approve a control addressing",
    "assign an owner, cadence, and evidence source",
    "Update the policy to define owner, cadence",
]

BAD_DESC_SIGNALS = ["===", "---", "END OF DOCUMENT", "END OF POLICY", "END OF EXCERPT"]


def is_boilerplate_gap(text: str) -> bool:
    return bool(text) and any(s in text for s in BOILERPLATE_GAP_SIGNALS)


def is_boilerplate_rem(text: str) -> bool:
    return bool(text) and any(s in text for s in BOILERPLATE_REM_SIGNALS)


def is_bad_description(text: str) -> bool:
    if not text or not text.strip():
        return True
    t = text.strip()
    if "\n" in t:
        return True
    if any(s in t for s in BAD_DESC_SIGNALS):
        return True
    if len(t) > 200:
        return True
    if t.startswith('"'):
        return True
    return False


# ─────────────────────────────────────────────────────────────
# TEXT GENERATORS
# ─────────────────────────────────────────────────────────────
def get_description(cid: str, title: str) -> str:
    c = CONTROLS.get(cid)
    if c:
        return c["description"]
    # Generic fallback — derive from title
    t = title.lower().rstrip(".")
    return f"Organisations shall formally define, implement, and evidence controls for {t} in accordance with applicable framework requirements."


def get_gap(cid: str, title: str, status: str) -> str:
    c = CONTROLS.get(cid)
    if c:
        key = "gap_gap" if status == "Gap" else "gap_partial"
        return c.get(key, c.get("gap_partial", ""))
    # Fallback
    t = title.lower().rstrip(".")
    if status == "Gap":
        return f"No policy, procedure, or control for {t} is present in the document; the control is entirely absent."
    return f"The document references {t} at a high level but lacks defined scope, responsible owner, review cadence, and evidence requirements."


def get_remediation(cid: str, title: str, status: str) -> str:
    c = CONTROLS.get(cid)
    if c:
        key = "rem_gap" if status == "Gap" else "rem_partial"
        return c.get(key, c.get("rem_partial", ""))
    # Fallback
    t = title.lower().rstrip(".")
    if status == "Gap":
        return f"Develop and approve a {t} policy; assign a named owner, define scope and evidence requirements, and implement within 30 days."
    return f"Expand the existing {t} section to define responsible owner, review cadence, and required evidence artefacts."


# ─────────────────────────────────────────────────────────────
# REQUIREMENT FIXER
# ─────────────────────────────────────────────────────────────
def fix_requirement(req: dict) -> dict:
    """Returns dict of changed field counts."""
    changed = {"desc": 0, "gap": 0, "rem": 0, "status": 0}

    cid    = req.get("id", "")
    title  = req.get("title", "")
    status = req.get("status", "Partial")
    ev     = (req.get("evidence", "") or "").strip()

    # Step 2 — Fix description
    desc = req.get("description", "") or ""
    if is_bad_description(desc):
        req["description"] = get_description(cid, title)
        changed["desc"] = 1

    # Step 3 — Fix boilerplate gap
    gap = (req.get("gap", "") or "").strip()
    if gap and is_boilerplate_gap(gap):
        req["gap"] = get_gap(cid, title, status)
        changed["gap"] = 1

    # Step 3 — Fix boilerplate remediation
    rem = (req.get("remediation", "") or "").strip()
    if rem and is_boilerplate_rem(rem):
        req["remediation"] = get_remediation(cid, title, status)
        changed["rem"] = 1

    # Step 5 — Fix false Partial
    # Re-read evidence in case it was already updated above
    ev_current = (req.get("evidence", "") or "").strip()
    if status == "Partial" and (not ev_current or ev_current == "No direct evidence found"):
        req["status"] = "Gap"
        changed["status"] = 1

    return changed


def fix_ga_response(data: dict) -> dict:
    """Fix a parsed gap_analysis assistant JSON in-place. Returns stats dict."""
    stats = {"desc": 0, "gap": 0, "rem": 0, "status": 0, "dup_ev": 0}
    reqs = data.get("requirements", [])
    if not reqs:
        return stats

    # Step 4 — Fix duplicate evidence
    ev_to_indices: dict = {}
    for i, r in enumerate(reqs):
        ev = (r.get("evidence", "") or "").strip()
        if ev and ev != "No direct evidence found":
            ev_to_indices.setdefault(ev, []).append(i)

    for ev, indices in ev_to_indices.items():
        if len(indices) > 1:
            # Keep first occurrence (most likely the best match); strip from rest
            for idx in indices[1:]:
                r = reqs[idx]
                cid   = r.get("id", "")
                title = r.get("title", "")
                old_status = r.get("status", "")
                if old_status == "Compliant":
                    r["status"] = "Partial"
                    # gap field should now be populated
                    if not (r.get("gap", "") or "").strip():
                        r["gap"] = get_gap(cid, title, "Partial")
                r["evidence"] = "No direct evidence found"
                stats["dup_ev"] += 1

    # Fix each requirement
    for r in reqs:
        c = fix_requirement(r)
        for k in ("desc", "gap", "rem", "status"):
            stats[k] += c[k]

    return stats


# ─────────────────────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────────────────────
def main():
    total_lines        = 0
    ga_lines           = 0
    modified_records   = 0
    total_desc         = 0
    total_gap          = 0
    total_rem          = 0
    total_status       = 0
    total_dup_ev       = 0
    parse_errors       = 0

    # Post-fix phrase counters for Step 6
    new_gap_counter    = Counter()
    new_rem_counter    = Counter()

    print("Processing dataset …", flush=True)

    with open(INPUT_PATH, encoding="utf-8") as fin, \
         open(OUTPUT_PATH, "w", encoding="utf-8") as fout:

        for lineno, raw_line in enumerate(fin, 1):
            total_lines += 1
            if lineno % 5000 == 0:
                print(f"  … {lineno:,} lines processed", flush=True)

            try:
                rec = json.loads(raw_line)
            except json.JSONDecodeError:
                fout.write(raw_line)
                continue

            if rec.get("task") != "gap_analysis":
                fout.write(raw_line)
                continue

            ga_lines += 1

            # Find assistant message
            asst_idx = None
            for i, msg in enumerate(rec["messages"]):
                if msg["role"] == "assistant":
                    asst_idx = i
                    break

            if asst_idx is None:
                fout.write(raw_line)
                continue

            raw_content = rec["messages"][asst_idx]["content"]
            try:
                data = json.loads(raw_content)
            except json.JSONDecodeError:
                parse_errors += 1
                fout.write(raw_line)
                continue

            # Apply fixes
            stats = fix_ga_response(data)

            if any(v > 0 for v in stats.values()):
                modified_records += 1
                total_desc   += stats["desc"]
                total_gap    += stats["gap"]
                total_rem    += stats["rem"]
                total_status += stats["status"]
                total_dup_ev += stats["dup_ev"]

            # Collect post-fix phrases
            for r in data.get("requirements", []):
                g = (r.get("gap", "") or "").strip()
                rm = (r.get("remediation", "") or "").strip()
                if g:
                    new_gap_counter[g] += 1
                if rm:
                    new_rem_counter[rm] += 1

            # Serialise fixed content
            new_content = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            rec["messages"][asst_idx]["content"] = new_content
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"\nDone. Output: {OUTPUT_PATH}")
    print()
    print("=" * 60)
    print("STEP 6 — POST-FIX REPORT")
    print("=" * 60)
    print(f"Total lines in/out:                 {total_lines:,}")
    print(f"gap_analysis records processed:     {ga_lines:,}")
    print(f"Parse errors (skipped unchanged):   {parse_errors:,}")
    print(f"Records modified:                   {modified_records:,}")
    print()
    print(f"Description fields generated:       {total_desc:,}")
    print(f"Boilerplate gap phrases replaced:   {total_gap:,}")
    print(f"Boilerplate rem phrases replaced:   {total_rem:,}")
    print(f"Duplicate evidence resolved:        {total_dup_ev:,}")
    print(f"False Partial → Gap downgrades:     {total_status:,}")
    print()
    print("New top 10 most common GAP phrases (should be diverse):")
    for phrase, cnt in new_gap_counter.most_common(10):
        print(f"  [{cnt:6,}] {phrase[:110]}")
    print()
    print("New top 10 most common REMEDIATION phrases (should be diverse):")
    for phrase, cnt in new_rem_counter.most_common(10):
        print(f"  [{cnt:6,}] {phrase[:110]}")

    # ── Quick validation sample ─────────────────────────────────
    print()
    print("Validating output file (spot-check 500 random lines) …")
    import random
    with open(OUTPUT_PATH, encoding="utf-8") as fcheck:
        all_lines = fcheck.readlines()

    out_count = len(all_lines)
    print(f"  Output line count: {out_count:,} (input: {total_lines:,}) — ", end="")
    print("MATCH" if out_count == total_lines else "MISMATCH ← ERROR")

    sample_indices = random.sample(range(len(all_lines)), min(500, len(all_lines)))
    errors = 0
    for idx in sample_indices:
        try:
            json.loads(all_lines[idx])
        except Exception as e:
            print(f"  JSON error at output line {idx+1}: {e}")
            errors += 1
    if errors == 0:
        print("  All 500 sampled lines are valid JSON — OK")
    else:
        print(f"  {errors} invalid JSON lines found!")

    print()
    print("Finished.")


if __name__ == "__main__":
    main()
