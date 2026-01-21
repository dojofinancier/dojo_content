# Note Authoring Directive — ERCI/CIRE

## Purpose

This directive defines how to **author comprehensive, textbook-style notes** for each ERCI syllabus element. Notes are the foundation for all downstream content (MCQs, exams, flashcards).

---

## Prerequisites

Before authoring a note for `element_id`:

1. **PrimaryStore populated** — Element has `status = "covered"` or `status = "partial"` with ≥3 sources
2. **Coverage report reviewed** — Understand which sources are available and their tiers
3. **Previous elements complete** — If element builds on earlier concepts, those notes should exist

---

## Authoring Process

### Step 1: Retrieve Context

```
Input: element_id (e.g., "3.5")

Actions:
1. Load syllabus element from syllabus_elements.json
   - Extract: title, cognitive_level, sub_points, keywords

2. Retrieve chunks from PrimaryStore
   - Query: semantic search for element description + keywords
   - Filter: element_sources mapping
   - Sort: by tier (A first), then relevance

3. Load related element notes (if cross-referenced)

Output: context_bundle = {
  element: {...},
  chunks: [...],
  related_notes: [...]
}
```

**Execution:** `core/execution/notes/retrieve_context.py --element 3.5`

### Step 2: Analyze & Plan

Before writing, analyze the source material:

**Gap Analysis:**
- Which sub-points have strong source coverage?
- Which sub-points need supplemental research?
- Are there contradictions between sources?

**Cognitive Level Planning:**
- What must the learner **memorize**? (Connaître)
- What must they **explain**? (Comprendre)
- What must they **calculate/apply**? (Mettre en application)
- What must they **evaluate/compare**? (Analyser)

**Example Planning:**
- For "Mettre en application" items: plan 2-3 worked examples
- For "Analyser" items: plan scenario-based discussions
- Match exam question style from syllabus

### Step 3: Write the Note

Follow the **Note Template** (see section below).

**Writing Guidelines:**

| Aspect | Guideline |
|--------|-----------|
| **Language** | French only. Professional but accessible. |
| **Tone** | Pedagogical — explain concepts clearly, don't assume prior knowledge. |
| **Structure** | Use headings liberally. Short paragraphs (3-5 sentences). |
| **Terminology** | Use official French terms. Define acronyms on first use. |
| **Examples** | Concrete, realistic. Match Canadian context. |
| **Calculations** | Show all steps. Use realistic numbers. |
| **Length** | 1,500–4,000 words depending on element complexity. |

**Cognitive Level Markers:**

Use visual indicators to flag exam-critical depth:

```markdown
🔵 **À retenir** : [Facts to memorize — Connaître level]

🟢 **À comprendre** : [Concepts to explain — Comprendre level]

🟡 **Application** : [Skills to demonstrate — Appliquer level]
[Worked example follows]

🔴 **Analyse** : [Scenarios to evaluate — Analyser level]
[Case scenario follows]
```

### Step 4: Add Examples

**Requirements:**
- Every "Mettre en application" sub-point needs **at least one worked example**
- Every "Analyser" sub-point needs **at least one scenario**

**Example Format:**

```markdown
#### Exemple pratique : [Title]

**Situation :** [Set up the scenario in 2-3 sentences]

**Données :**
- [Relevant data point 1]
- [Relevant data point 2]

**Solution :**

[Step-by-step walkthrough]

1. [First step with explanation]
2. [Second step with calculation if applicable]
3. [Conclusion]

**Point clé :** [The takeaway that would appear on an exam]
```

**Calculation Example Format:**

```markdown
#### Exemple de calcul : [Title]

**Énoncé :** [Problem statement matching exam style]

**Données :**
| Élément | Valeur |
|---------|--------|
| ... | ... |

**Calcul :**

$$
\text{Formule} = \frac{\text{Numérateur}}{\text{Dénominateur}}
$$

$$
= \frac{X}{Y} = Z
$$

**Réponse :** [Final answer with units]

**Interprétation :** [What this result means in context]
```

### Step 5: Add Cross-References

Link to related elements where concepts connect:

```markdown
> 📎 **Voir aussi :** Élément 3.4 pour les types de comptes offerts aux clients de détail.

> 📎 **Lien avec :** Élément 6.9 discute des mêmes types de comptes dans le contexte de l'exécution des ordres.
```

**Cross-reference rules:**
- Link forward and backward (even if target note doesn't exist yet)
- Use consistent format: "Élément X.Y"
- Brief description of the connection

### Step 6: Flag Volatile Facts

Any fact that may change (thresholds, deadlines, dollar amounts):

```markdown
Le seuil pour être considéré comme client institutionnel est de **10 millions de dollars** en titres et lingots de métaux précieux. [VOLATILE — source: Règle OCRI 31-103, vérifié 2025-01]
```

Add to `volatile_facts_registry.json`:
```json
{
  "element_id": "2.2",
  "fact": "Seuil client institutionnel: 10 millions $",
  "source": "Règle OCRI 31-103",
  "retrieved_at": "2025-01-19",
  "next_review": "2025-07-19"
}
```

### Step 7: Cite Sources

End each note with sources used:

```markdown
## Sources

| Tier | Source | Consulté |
|------|--------|----------|
| A | OCRI — Règles visant les courtiers en placement, section 3 | 2025-01-15 |
| A | Règlement 31-103, art. 1.1 | 2025-01-15 |
| B | CSI — CCVM, chapitre 12 | 2025-01-10 |
```

### Step 8: Extract Downstream Metadata

After note is complete, extract metadata for MCQ/flashcard generation:

```json
{
  "element_id": "3.5",
  "cognitive_levels": ["connaître", "comprendre"],

  "key_terms": [
    {
      "term": "Compte sans conseils",
      "definition": "Compte où le courtier ne fournit pas de recommandations...",
      "flashcard_suitable": true
    }
  ],

  "testable_facts": [
    {
      "fact": "Un compte sans conseils ne permet pas au courtier de faire des recommandations de placement",
      "level": "connaître",
      "mcq_suitable": true,
      "distractor_hints": ["compte avec conseils", "compte géré", "compte carte blanche"]
    }
  ],

  "calculations": [
    {
      "formula": "Rendement = (Valeur finale - Valeur initiale) / Valeur initiale",
      "example_in_note": true,
      "mcq_calculation_suitable": true
    }
  ],

  "scenarios": [
    {
      "title": "Choix de type de compte pour un client",
      "description": "Client autonome vs client nécessitant des conseils",
      "level": "analyser",
      "case_study_suitable": true
    }
  ],

  "cross_references": ["3.4", "6.9"],

  "exam_tips": [
    "Distinguer clairement les 4 types de comptes",
    "Savoir quelle responsabilité incombe au courtier dans chaque type"
  ]
}
```

**Execution:** `core/execution/notes/extract_downstream_metadata.py --element 3.5`

---

## Note Template

```markdown
# Élément [X.Y] : [Titre officiel du syllabus]

## Résumé de l'élément

[2-3 phrases décrivant ce que couvre cet élément et pourquoi c'est important pour un représentant en placement. Contextualiser dans la pratique professionnelle.]

---

## Objectifs d'apprentissage

Selon le programme de l'ERCI, le candidat doit :

> [Citation exacte du syllabus pour cet élément]

**Niveau cognitif principal :** [Connaître / Comprendre / Mettre en application / Analyser]

### Décomposition des objectifs

- 🔵 **Connaître :**
  - [Sous-point 1 à mémoriser]
  - [Sous-point 2 à mémoriser]

- 🟢 **Comprendre :**
  - [Concept 1 à expliquer]
  - [Concept 2 à expliquer]

- 🟡 **Appliquer :**
  - [Compétence 1 à démontrer]

- 🔴 **Analyser :**
  - [Scénario type à évaluer]

---

## Contenu détaillé

### [Sous-titre 1 : Premier concept majeur]

[Paragraphes explicatifs en prose. Style textbook — complet mais accessible. Définir les termes, expliquer les concepts, donner le contexte réglementaire.]

[Suite du contenu...]

#### Points clés

- [Point important 1]
- [Point important 2]
- [Point important 3]

#### Exemple pratique

**Situation :** [Description du scénario]

[Développement de l'exemple...]

**Point clé :** [Enseignement principal]

---

### [Sous-titre 2 : Deuxième concept majeur]

[Continuer le même pattern...]

---

### [Sous-titre 3 : Calculs ou applications] (si applicable)

[Explication de la méthodologie]

#### Exemple de calcul

**Énoncé :** [Problème style examen]

**Solution :**
[Étapes détaillées]

---

## Liens avec d'autres éléments

> 📎 **Prérequis :** Élément X.Y — [Brève description du lien]

> 📎 **Voir aussi :** Élément X.Y — [Brève description du lien]

> 📎 **Approfondi dans :** Élément X.Y — [Brève description du lien]

---

## Points d'attention pour l'examen

⚠️ **Pièges courants :**
- [Piège 1 que les candidats font souvent]
- [Piège 2]

✅ **Concepts fréquemment testés :**
- [Concept 1]
- [Concept 2]

📐 **Formules à retenir :** (si applicable)
- [Formule 1]
- [Formule 2]

---

## Résumé en points

Pour révision rapide :

1. [Point de synthèse 1]
2. [Point de synthèse 2]
3. [Point de synthèse 3]
4. [Point de synthèse 4]
5. [Point de synthèse 5]

---

## Sources

| Tier | Source | Section | Consulté |
|------|--------|---------|----------|
| A | [Source Tier A] | [Section pertinente] | [Date] |
| B | [Source Tier B] | [Section pertinente] | [Date] |

---

*Note générée le [DATE] — Version [X.X]*
*Élément couvert à [XX]% selon PrimaryStore*
```

---

## Quality Validation

Before marking a note as complete, validate:

### Completeness Checklist

- [ ] **All sub-points addressed** — Every bullet from syllabus covered
- [ ] **Cognitive levels marked** — 🔵🟢🟡🔴 indicators present
- [ ] **Examples included** — ≥1 per "Mettre en application" sub-point
- [ ] **Scenarios included** — ≥1 per "Analyser" sub-point (if applicable)
- [ ] **Cross-references added** — Links to related elements
- [ ] **Sources cited** — All sources with tier classification
- [ ] **Volatile facts flagged** — [VOLATILE] tags where needed
- [ ] **Exam tips included** — Practical guidance for test-takers

### Quality Metrics

| Metric | Minimum | Target |
|--------|---------|--------|
| Word count | 1,500 | 2,500-3,500 |
| Examples | 1 per application item | 2-3 per element |
| Sources cited | 2 | 4-6 |
| Cross-references | 1 | 3-5 |

### Validation Script

```bash
python core/execution/notes/validate_note.py --element 3.5
```

**Output:**
```
Validating note for element 3.5...
✓ All 5 sub-points addressed
✓ Cognitive levels marked (2 connaître, 2 comprendre, 1 appliquer)
✓ 2 examples found (minimum: 1)
✓ 3 sources cited
✓ 2 cross-references
✓ 1 volatile fact flagged
✓ Word count: 2,847 (target: 1,500-4,000)

VALIDATION PASSED
```

---

## Batch Processing

For processing multiple elements:

```bash
# Generate notes for all elements in a section
python core/execution/notes/batch_generate.py --section 3

# Generate notes for specific range
python core/execution/notes/batch_generate.py --start 1.1 --end 1.11

# Resume from last incomplete
python core/execution/notes/batch_generate.py --resume
```

**Status Tracking:**

```json
// courses/erci/config/notes_status.json
{
  "1.1": {"status": "approved", "version": 1, "word_count": 2450},
  "1.2": {"status": "approved", "version": 1, "word_count": 1890},
  "1.3": {"status": "draft", "version": 1, "word_count": 2100},
  "1.4": {"status": "todo", "version": 0, "word_count": 0}
}
```

---

## Output Location

```
courses/erci/output/notes/
├── element_1/
│   ├── 1.1_apercu_acvm.md
│   ├── 1.2_role_ocri.md
│   └── ...
├── element_2/
│   ├── 2.1_modele_relation_client.md
│   └── ...
├── ...
├── metadata/
│   ├── 1.1_metadata.json
│   ├── 1.2_metadata.json
│   └── ...
└── notes_status.json
```

---

## Revision Process

If a note fails validation or needs improvement:

1. **Identify issue** — Review validation output
2. **Update note** — Edit content to address gaps
3. **Increment version** — Update version number in footer
4. **Re-validate** — Run validation script again
5. **Re-extract metadata** — Regenerate downstream metadata

**Version Control:**
- Keep previous versions in `courses/erci/tmp/notes/archive/`
- Only latest version in `courses/erci/output/notes/`

---

## Integration with Downstream

Once notes are approved:

1. **MCQ Generation** — Use `core/directives/mcq/WORKFLOW.md`
   - Input: `metadata/*.json` → `testable_facts`, `key_terms`

2. **Flashcard Generation** — Use `core/directives/flashcards/WORKFLOW.md`
   - Input: `metadata/*.json` → `key_terms`, `definitions`

3. **Practice Exam** — Use `core/directives/practice_exam/WORKFLOW.md`
   - Input: MCQ bank + exam weights

Notes are the **single source of truth**. All downstream content traces back to notes.

---

## Troubleshooting

### "Insufficient source coverage"
- Run `compute_coverage.py` to check element status
- May need to run additional source discovery for this element
- Consider Tier C sources as supplement

### "Contradictions between sources"
- Document both perspectives in the note
- Prefer Tier A source when in conflict
- Flag for manual review if unresolvable

### "Missing examples for application items"
- Check syllabus for example question styles (page 3)
- Create realistic Canadian financial scenarios
- Use plausible numbers and company names

### "Note too short"
- Review sub-points — likely missing coverage
- Add more explanatory context
- Include additional examples

---

## Change Log

| Date | Version | Changes |
|------|---------|---------|
| 2025-01-19 | 1.0 | Initial directive — comprehensive note authoring process |
