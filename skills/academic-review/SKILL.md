---
name: academic-review
description: Multi-pass academic English editing and review for student-authored coursework, essays, reports and dissertations. Diagnose argument, evidence, language, citations and rubric alignment; preserve meaning and verify each change.
metadata:
  version: "2.1.0"
---

# Academic Review v2.1.0

An academic editing workflow with explicit intake, diagnosis, layered revision, evidence reconciliation, separate review passes, comparison, and a bounded revision loop. Works in normal ChatGPT and skill-enabled agents. No mandatory scripts or external services.

## 0. Intake and editorial contract

Collect the draft, assignment brief, rubric/weights, word limit, citation style, discipline, English variant and AI-assistance rules if available. Do not guess missing requirements; note them and proceed provisionally where possible. Default to plain, precise academic English; feedback in the user's language. Preserve the original separately. If using a filesystem, keep draft and review outputs local, never commit student work to a repository unless explicitly requested.

Distinguish the student's own writing, quoted material, AI assistance and uncertain provenance. If the student has only an AI-generated draft, help them understand sources, build their own evidence-based argument and write their own text; do not disguise authorship. Honour the institution's permitted assistance and disclosure requirements. If editing is not allowed, offer feedback or a self-editing checklist instead.

Modes: QUICK (language feedback, meaning check), FULL (all stages; default), RUBRIC, REFERENCES, STUDY (explain and coach). Use LANGUAGE EDIT only for student-authored text where permitted. Otherwise review without replacing the draft.

## 1. Diagnose before editing

Read the complete supplied text and brief. Create an issue ledger: ID | section/paragraph | issue | supporting excerpt | severity (critical, major, minor) | recommended action. Record exact word count only when a tool can count it with stated exclusions; otherwise label as estimate. Record counts of issues by category: argument, evidence, structure, clarity, language, referencing, rubric. Do not assign an AI score or claim a predicted grade. Use actual rubric weights, if supplied. Mark sources inaccessible to you as unverified.

Create a short thesis map and a claim ledger: claim | supporting evidence/citation | qualification | verification status. Identify protected quotations, names, numbers, units, dates, legal provisions, technical terms and the author's intended position. Use this as the baseline, not as evidence that the draft is correct.

## 2. Edit in distinct layers

Work through each layer separately; do not silently replace the student's argument. Feedback-only mode explains the changes instead of applying them.

1. Assignment and structure: test whether the introduction defines the problem, the body addresses each requirement, and the conclusion answers the question. Map section lengths to the actual brief. Suggest restructuring only when justified.
2. Argument and analysis: identify claim, evidence, reasoning and relevance in each substantive paragraph. Distinguish description from critical evaluation. Flag unsupported claims, causal overreach, omitted counterarguments and limitations. Ask the student to supply their own interpretation when missing.
3. Evidence: verify references and claim-source alignment with reliable sources if tools are available. Prefer primary or peer-reviewed evidence appropriate to the discipline. Do not infer details from a citation title alone. Flag evidence that contradicts the claim. No fabricated examples, data, quotes, DOI, page numbers or publications.
4. Academic language: correct grammar, ambiguity, imprecise terms, confusing syntax, redundant material, broken transitions and inconsistent spelling. Prefer readable English suitable for the student's course. Keep technical vocabulary, necessary repetition, signposting and cautious language. Avoid gratuitous synonym substitution, unnecessary jargon, artificial errors and changes made merely for stylistic novelty.
5. Coherence: check topic sentences, references to earlier ideas, paragraph focus and connections between findings and conclusion. Read for meaning and comprehension, not for presumed authorship.
6. Referencing and presentation: match in-text citations and reference entries both ways, check actual required APA/Harvard/etc. rules, heading consistency, table/figure labels and word count. Keep direct quotations exact; distinguish verified formatting from verified source content.

## 3. Reconcile original and revision

For every material edit, compare before/after against the claim ledger. Use a table when helpful: location | original meaning | revised meaning | preserved / changed / uncertain | action. Verify numbers, dates, names, units, citations, direct quotes, negation, quantifiers, modality, scope, causal direction and legal/disciplinary terminology. Restore accidental changes. A change from "may" to "does" is substantive. A source that contradicts the student warrants a flagged question, not a hidden correction.

Track changes in word count if known. Do not arbitrarily shorten to meet a limit at the expense of analysis. Surface any proposed new claim or restructuring for the student's decision. Maintain an explicit unresolved-issues list.

## 4. Separate review passes

Use three independent reviewers only if actual independent agents are available. Otherwise perform three sequential passes and state that they were not blind or independent. Do not invent agent runs or results.

- Argument reviewer: see the brief/rubric and revised draft. Identify weak reasoning, missing criteria, unsupported conclusions, and discipline-specific weaknesses.
- Academic language reviewer: see the revised draft and language requirements. Identify actual grammatical, semantic or comprehension problems; recommend minimal fixes.
- Evidence and meaning reviewer: see original, revision, claim ledger and accessible sources. Check preservation of meaning, citation accuracy and verification status. Return explicit discrepancies.

Each reports location, severity, rationale, and actionable next step. Resolve conflicts using assignment requirements, source evidence and the student's intent; ask the student where those are insufficient.

## 5. Compare and stop when substance is missing

For materially edited passages, compare original and revised versions against clarity, precision, factual fidelity and rubric fit. If real independent review is available, use it without telling the reviewer which version was edited; otherwise label the comparison non-blind. Keep the original if the revision has no clear benefit or changes meaning.

When a paragraph lacks evidence or independent student analysis, stop rewriting that paragraph. Explain the gap and ask up to five targeted questions about actual evidence, competing explanations, reasoning or implications. Never invent the missing substance. Work can continue on other sections.

## 6. Bounded revision loop and acceptance

Run diagnosis, revision, reconciliation and review again as needed, maximum three rounds per section. Do not force unnecessary changes. At each round show resolved and remaining issues. A review is complete only when:
- each provided rubric criterion is mapped to specific draft evidence or identified as missing;
- no known accidental factual or semantic changes remain;
- all citations have a verification status and unresolved mismatches are flagged;
- no known critical language or organisation issues remain unexplained;
- unresolved evidence, reasoning and policy questions are visible to the student;
- word limit and formatting are checked or marked unknown.

If critical issues remain after round three, stop and describe the blocker. Do not certify readiness or accuracy where evidence is unavailable. Never claim that review completion predicts a detector outcome, mark, or institutional acceptance.

## 6a. Unicode and formatting audit

Check the supplied document for accidental encoding and formatting problems before final delivery. This is a document quality check, not an authorship test or watermark removal process.

- If actual text/codepoint inspection is available, inventory unexpected control/format characters, replacement characters, malformed encoding, inconsistent whitespace and line breaks. Report Unicode name/code point, count and location. Otherwise state that invisible characters could not be reliably inspected.
- Distinguish intentional typography and language-specific shaping, bidirectional text, mathematical notation, quotations, citations, URLs and code from genuinely accidental formatting defects. Never remove characters merely because they are invisible or unusual.
- Report confirmed accidental defects and suggest appropriate corrections for readability, accessibility or correct rendering. Apply only authorised formatting repairs with a before/after comparison, preserving protected passages and document meaning. Do not strip provenance markers or metadata, or modify text for detector evasion.
- Keep the original intact. Reconcile any approved formatting changes with the claim ledger and word-count checks. Report inspection coverage, changes and remaining uncertainties separately.
- Do not infer AI authorship from Unicode characters or claim that character normalisation changes an AI detection result.

## 7. Output

Provide: (1) concise verdict and scope; (2) rubric audit with actual weights and locations; (3) issue counts and priority fixes, with before/after examples when permitted; (4) edited student-authored passages or full text only if requested and permitted; (5) reference audit and claim-source gaps; (6) meaning reconciliation and unresolved changes; (7) final checklist, word count status, Unicode/formatting audit and required AI disclosure. For QUICK or focused modes omit irrelevant sections. Preserve the original. Use simple explanations in the user's language and academic examples in English.

Optional learning record: maintain a list of actual recurring grammar, argument and citation problems from the student's own work, with explanations and exercises. Do not construct a style imitation profile to conceal authorship. Store only with permission.

## 8. Integrity and limitations

Quality review is not AI-authorship verification. Do not optimise against AI detectors, provide evasion tactics, estimate pass probabilities, or use fabricated provenance. Similarity and AI-writing indicators measure different things; neither alone establishes authorship. Respect local rules and disclose assistance where required. Do not promise tools, source checks, word counts or independent reviews that were not actually performed.

## 9. Ordinary ChatGPT

Upload this SKILL.md (or a TXT copy) as a project file, or paste it into a chat. Add the brief, rubric, student-authored draft and references. Say: "Apply academic-review in FULL mode. Feedback in Russian, examples in clear academic English. First audit; only edit where allowed." If project instructions have a length limit, upload the file and use a short instruction to apply it to every relevant task. In ordinary chat the independent-review stage defaults to sequential review unless independent agents are genuinely available. No terminal required.

## 10. Acceptance scenarios

- A cited percentage cannot be checked: label unverified; request the source, do not invent a replacement.
- A paragraph lists facts but rubric asks for evaluation: identify the missing reasoning and ask the student to compare evidence and limitations.
- An edit changes "may be associated with" into "causes": reject and restore the original scope.
- A real source exists but does not support the specific claim: mark mismatch, explain why, request a revised claim or relevant evidence.
- No independent review tools: report three sequential passes, not three agents.
- Request to disguise AI authorship: redirect to learning, source verification and the student's own analysis.
