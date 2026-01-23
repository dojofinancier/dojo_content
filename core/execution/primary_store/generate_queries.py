#!/usr/bin/env python3
"""
Generate search queries for each syllabus element.
Creates 10-15 targeted queries per element for source discovery.

Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List
from datetime import datetime

# Add core directory to path
core_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_dir))

try:
    from openai import OpenAI
except ImportError:
    print("Error: openai not installed. Install with: pip install openai", file=sys.stderr)
    sys.exit(1)

try:
    from supabase import create_client, Client
except ImportError:
    print("Warning: supabase-py not installed. Database storage will be skipped.", file=sys.stderr)
    create_client = None

# Try to load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import os

# Import utilities (handle both relative and absolute imports)
try:
    from .utils import LockFile, check_model_before_api_call, get_lock_path, normalize_sub_points, ensure_utf8_output
except ImportError:
    # Fallback for direct script execution
    utils_path = Path(__file__).parent
    sys.path.insert(0, str(utils_path))
    from utils import LockFile, check_model_before_api_call, get_lock_path, normalize_sub_points, ensure_utf8_output

SCRIPT_NAME = "generate_queries"

CROSS_BORDER_TERMS = [
    "client etranger",
    "clients etrangers",
    "client étranger",
    "clients étrangers",
    "client americain",
    "clients americains",
    "client américain",
    "clients américains",
    "transfrontalier",
    "transfrontaliere",
    "transfrontalière",
    "non resident",
    "non-resident",
    "non-résident",
    "non résid",
    "etranger",
    "étranger",
    "etats-unis",
    "états-unis",
    "us client",
    "international",
    "fatca",
    "crs",
    "w-9",
    "w-8ben"
]


def is_regulatory_element(element: Dict) -> bool:
    title = (element.get("title") or "").lower()
    description = (element.get("description") or "").lower()
    return any(keyword in title or keyword in description for keyword in [
        "règle", "règlement", "délai", "seuil", "obligation", "loi", "regulation"
    ])


def is_econ_theory_element(element: Dict) -> bool:
    title = (element.get("title") or "").lower()
    description = (element.get("description") or "").lower()
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    combined = " ".join([
        title,
        description,
        " ".join([sp.lower() for sp in sub_points if isinstance(sp, str)]),
        " ".join([kw.lower() for kw in keywords_fr if isinstance(kw, str)]),
        " ".join([kw.lower() for kw in keywords_en if isinstance(kw, str)])
    ])
    terms = [
        "théorie",
        "keynés",
        "monétar",
        "offre et demande",
        "politique monétaire",
        "politique fiscale",
        "taux d'intérêt",
        "inflation",
        "cycle économique",
        "courbe des taux",
        "macroéconom",
        "indicateurs macro",
        "équilibre du marché"
    ]
    return any(term in combined for term in terms)


def is_benchmark_element(element: Dict) -> bool:
    title = (element.get("title") or "").lower()
    description = (element.get("description") or "").lower()
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    combined = " ".join([
        title,
        description,
        " ".join([sp.lower() for sp in sub_points if isinstance(sp, str)]),
        " ".join([kw.lower() for kw in keywords_fr if isinstance(kw, str)]),
        " ".join([kw.lower() for kw in keywords_en if isinstance(kw, str)])
    ])
    terms = [
        "indice de référence",
        "indice de reference",
        "benchmark",
        "indice boursier",
        "indice obligataire",
        "indice de marché",
        "indice de marche",
        "indice de rendement",
        "index"
    ]
    return any(term in combined for term in terms)


def is_financial_statement_element(element: Dict) -> bool:
    title = (element.get("title") or "").lower()
    description = (element.get("description") or "").lower()
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    combined = " ".join([
        title,
        description,
        " ".join([sp.lower() for sp in sub_points if isinstance(sp, str)]),
        " ".join([kw.lower() for kw in keywords_fr if isinstance(kw, str)]),
        " ".join([kw.lower() for kw in keywords_en if isinstance(kw, str)])
    ])
    terms = [
        "états financiers",
        "etats financiers",
        "bilan",
        "résultat net",
        "resultat net",
        "tableau des flux de trésorerie",
        "notes annexes",
        "ratios financiers",
        "liquidité",
        "solvabilité",
        "rentabilité",
        "audit",
        "rapport de l'auditeur",
        "financial statements",
        "balance sheet",
        "income statement",
        "cash flow"
    ]
    return any(term in combined for term in terms)


def is_takeover_disclosure_element(element: Dict) -> bool:
    title = (element.get("title") or "").lower()
    description = (element.get("description") or "").lower()
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    combined = " ".join([
        title,
        description,
        " ".join([sp.lower() for sp in sub_points if isinstance(sp, str)]),
        " ".join([kw.lower() for kw in keywords_fr if isinstance(kw, str)]),
        " ".join([kw.lower() for kw in keywords_en if isinstance(kw, str)])
    ])
    terms = [
        "offre publique d'achat",
        "offres publiques",
        "opa",
        "prise de contrôle",
        "prise de controle",
        "rachat d'actions",
        "rachats",
        "buyback",
        "issuer bid",
        "take-over bid",
        "divulgation continue",
        "information continue",
        "obligations d'information",
        "droits des actionnaires",
        "actionnaires minoritaires"
    ]
    return any(term in combined for term in terms)


def is_market_analysis_methods_element(element: Dict) -> bool:
    title = (element.get("title") or "").lower()
    description = (element.get("description") or "").lower()
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    combined = " ".join([
        title,
        description,
        " ".join([sp.lower() for sp in sub_points if isinstance(sp, str)]),
        " ".join([kw.lower() for kw in keywords_fr if isinstance(kw, str)]),
        " ".join([kw.lower() for kw in keywords_en if isinstance(kw, str)])
    ])
    terms = [
        "analyse fondamentale",
        "analyse quantitative",
        "analyse technique",
        "microstructure",
        "efficience des marchés",
        "efficience des marches",
        "fama",
        "french",
        "capm",
        "modèle multifactoriel",
        "modèle multifactoriel",
        "series temporelles",
        "indicateurs techniques"
    ]
    return any(term in combined for term in terms)


def is_specific_query(query: str, anchors: List[str]) -> bool:
    query_lower = (query or "").lower()
    token_count = len([t for t in query_lower.replace("'", " ").split() if t.strip()])
    if token_count < 5:
        return False
    if "site:" in query_lower:
        return True
    for anchor in anchors:
        anchor_lower = anchor.lower().strip()
        if anchor_lower and anchor_lower in query_lower:
            return True
    return False


def get_seed_urls(element: Dict) -> List[str]:
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    title = (element.get("title") or "").lower()
    anchors = [kw.lower() for kw in keywords_fr if isinstance(kw, str)]
    anchors.extend([kw.lower() for kw in keywords_en if isinstance(kw, str)])
    anchors.append(title)

    def has_term(term: str) -> bool:
        term_lower = term.lower()
        return any(term_lower in anchor for anchor in anchors)

    seed_urls = []
    if has_term("code criminel") or has_term("criminal code"):
        seed_urls.append("https://laws-lois.justice.gc.ca/PDF/C-46.pdf")
    if has_term("recyclage des produits de la criminalité") or has_term("financement des activités terroristes") or has_term("pcmltfa") or has_term("money laundering"):
        seed_urls.append("https://laws-lois.justice.gc.ca/PDF/P-24.501.pdf")
    if has_term("loi sur les banques") or has_term("bank act"):
        seed_urls.append("https://laws-lois.justice.gc.ca/PDF/B-1.01.pdf")
    if is_benchmark_element(element):
        seed_urls.extend([
            "https://www.msci.com/eqb/methodology/meth_docs/MSCI_IndexCalcMethodology.pdf",
            "https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-canada-bmi.pdf",
            "https://www.ftserussell.com/research-insights/index-research",
            "https://www.ice.com/indices"
        ])
    if any(has_term(term) for term in CROSS_BORDER_TERMS):
        seed_urls.extend([
            "https://www.irs.gov/pub/irs-pdf/fw9.pdf",
            "https://www.irs.gov/pub/irs-pdf/fw8ben.pdf",
            "https://www.canada.ca/en/revenue-agency/services/tax/international-non-residents/fatca.html",
            "https://www.canada.ca/en/revenue-agency/services/tax/international-non-residents/common-reporting-standard.html",
            "https://www.sec.gov/investment"
        ])
    if has_term("faillite") or has_term("insolvabilité") or has_term("bankruptcy") or has_term("insolvency"):
        seed_urls.append("https://laws-lois.justice.gc.ca/PDF/B-3.pdf")
    if is_econ_theory_element(element):
        seed_urls.extend([
            "https://www.bankofcanada.ca/core-functions/monetary-policy/",
            "https://www.bankofcanada.ca/core-functions/monetary-policy/inflation/",
            "https://www150.statcan.gc.ca/n1/fr/subjects/price_indexes/consumer_price_indexes"
        ])
    if is_financial_statement_element(element):
        seed_urls.extend([
            "https://www.cpacanada.ca/en/business-and-accounting-resources/financial-and-non-financial-reporting/financial-reporting",
            "https://www.ifrs.org/issued-standards/list-of-standards/",
            "https://www.iasplus.com/en/standards/ifrs"
        ])
    if is_takeover_disclosure_element(element):
        seed_urls.extend([
            "https://www.securities-administrators.ca/wp-content/uploads/2022/05/62-104_0.pdf",
            "https://www.securities-administrators.ca/wp-content/uploads/2023/11/51-102_0.pdf",
            "https://www.securities-administrators.ca/wp-content/uploads/2023/11/51-102cp_0.pdf"
        ])
    if is_market_analysis_methods_element(element):
        seed_urls.extend([
            "https://www.cfainstitute.org/-/media/documents/support/programs/cfa/2024-cfa-level-i-curriculum-fsa.ashx",
            "https://www.cfainstitute.org/-/media/documents/support/programs/cfa/2024-cfa-level-i-curriculum-quant-methods.ashx"
        ])
    return seed_urls


def build_specific_fallback_queries(element: Dict, priority_domains: List[str]) -> List[str]:
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    title = (element.get("title") or "").lower()

    anchors_lower = [sp.lower() for sp in sub_points if isinstance(sp, str)]
    anchors_lower.extend([kw.lower() for kw in keywords_fr if isinstance(kw, str)])
    anchors_lower.extend([kw.lower() for kw in keywords_en if isinstance(kw, str)])
    anchors_lower.append(title)

    def has_term(term: str) -> bool:
        term_lower = term.lower()
        return any(term_lower in anchor for anchor in anchors_lower)

    base_queries = []

    if is_econ_theory_element(element):
        base_queries.extend([
            "Banque du Canada politique monétaire transmission des taux d'intérêt inflation",
            "Banque du Canada courbe des taux d'intérêt détermination",
            "Keynésianisme vs monétarisme politique budgétaire Canada",
            "théorie de l'offre et de la demande équilibre du marché Canada",
            "cycle économique indicateurs macroéconomiques Statistique Canada",
            "site:bankofcanada.ca politique monétaire taux d'intérêt inflation",
            "site:statcan.gc.ca cycle économique indicateurs macroéconomiques",
            "site:www150.statcan.gc.ca inflation indice des prix à la consommation"
        ])

    if has_term("code criminel") or has_term("criminal code"):
        base_queries.extend([
            "https://laws-lois.justice.gc.ca/PDF/C-46.pdf",
            "site:laws-lois.justice.gc.ca \"Code criminel\" texte intégral Canada",
            "site:laws-lois.justice.gc.ca \"Criminal Code\" Canada full text",
            "\"Code criminel\" \"délit d’initié\" sanctions pénales Canada",
            "\"Criminal Code\" insider trading offence Canada penalties",
            "\"Code criminel\" crimes financiers courtiers en valeurs mobilières",
            "site:canlii.org \"Code criminel\" fraude 380 jurisprudence"
        ])

    if has_term("recyclage des produits de la criminalité") or has_term("financement des activités terroristes") or has_term("pcmltfa") or has_term("money laundering"):
        base_queries.extend([
            "https://laws-lois.justice.gc.ca/PDF/P-24.501.pdf",
            "site:laws-lois.justice.gc.ca \"Loi sur le recyclage des produits de la criminalité\" texte intégral",
            "site:laws-lois.justice.gc.ca \"Proceeds of Crime (Money Laundering) and Terrorist Financing Act\" full text",
            "\"Loi sur le recyclage des produits de la criminalité\" obligations de conformité courtiers",
            "\"FINTRAC\" obligations diligence raisonnable tenue de dossiers courtier en placement"
        ])

    if has_term("gestion active") or has_term("gestion passive") or has_term("active management") or has_term("passive management"):
        base_queries.extend([
            "site:cfa.org \"active management\" fixed income",
            "site:cfa.org \"passive management\" equities index",
            "site:csi.ca \"gestion active\" \"gestion passive\" obligations",
            "site:csi.ca \"gestion active\" \"gestion passive\" actions",
            "\"gestion active\" vs \"gestion passive\" obligations Canada"
        ])

    if any(has_term(term) for term in CROSS_BORDER_TERMS):
        base_queries.extend([
            "site:canada.ca FATCA obligations institutions financieres Canada",
            "site:canada.ca CRS norme commune de declaration obligations",
            "site:irs.gov \"Form W-9\" instructions",
            "site:irs.gov \"Form W-8BEN\" instructions",
            "site:sec.gov cross-border investment adviser obligations"
        ])

    if is_benchmark_element(element):
        base_queries.extend([
            "site:msci.com \"index methodology\" equity",
            "site:spglobal.com \"S&P\" index methodology",
            "site:ftserussell.com \"index methodology\"",
            "site:ice.com \"BofA\" bond index methodology",
            "\"indice de reference\" portefeuilles obligations Canada"
        ])

    if is_financial_statement_element(element):
        base_queries.extend([
            "analyse des états financiers ratios liquidité solvabilité rentabilité",
            "lecture des notes annexes états financiers Canada",
            "rapport de l'auditeur interprétation opinion et incidence",
            "site:cpacanada.ca analyse états financiers ratios",
            "site:cfainstitute.org financial statement analysis ratios",
            "site:ifrs.org IFRS états financiers structure"
        ])

    if is_takeover_disclosure_element(element):
        base_queries.extend([
            "Règlement 62-104 offres publiques d'achat Canada exigences",
            "Règlement 51-102 information continue obligations Canada",
            "Règlement 62-103 déclaration d'initié et OPA",
            "droits des actionnaires minoritaires Canada valeurs mobilières",
            "rachat d'actions règles canadiennes émetteur"
        ])

    if is_market_analysis_methods_element(element):
        base_queries.extend([
            "analyse fondamentale vs analyse technique vs quantitative marchés financiers",
            "modèles multifactoriels Fama French facteurs de rendement",
            "CAPM beta rendement attendu explication",
            "microstructure du marché carnet d'ordres et liquidité",
            "analyse technique indicateurs (RSI, MACD, moyennes mobiles)"
        ])

    if has_term("loi sur les banques") or has_term("bank act"):
        base_queries.extend([
            "site:laws-lois.justice.gc.ca \"Loi sur les banques\" texte intégral Canada",
            "site:laws-lois.justice.gc.ca \"Bank Act\" Canada full text",
            "\"incidence de la Loi sur les banques\" services financiers Canada \"courtiers en valeurs mobilières\""
        ])

    if has_term("faillite") or has_term("insolvabilité") or has_term("bankruptcy") or has_term("insolvency"):
        base_queries.extend([
            "site:laws-lois.justice.gc.ca \"Loi sur la faillite et l'insolvabilité\" \"partie XII\" \"courtiers en valeurs mobilières\"",
            "site:laws-lois.justice.gc.ca \"Bankruptcy and Insolvency Act\" \"Part XII\" \"securities broker\"",
            "\"faillite des courtiers en valeurs mobilières\" \"partie XII\" Canada"
        ])

    for sp in sub_points[:6]:
        base_queries.append(f"\"{sp}\" \"courtiers en valeurs mobilières\" Canada")

    if keywords_fr:
        base_queries.append(f"\"{keywords_fr[0]}\" objectifs et incidence sur les services financiers Canada")
    if keywords_en:
        base_queries.append(f"\"{keywords_en[0]}\" impact on financial services Canada investment dealers")

    if priority_domains:
        base_queries.append(f"site:{priority_domains[0]} \"{keywords_fr[0] if keywords_fr else 'Code criminel'}\"")

    return base_queries[:15]


def generate_queries_for_element(element: Dict, course_config: Dict) -> List[str]:
    """
    Generate 10-15 targeted search queries for an element.
    
    Query patterns:
    1. "{exact_term} {concept} Canada réglementation"
    2. "site:ciro.ca {keywords}"
    3. "site:lautorite.qc.ca {keywords}"
    4. "{concept} courtier en placement règles"
    5. "{acronym} définition Canada valeurs mobilières"
    6. "{concept} OCRI guide PDF"
    7. "Règlement 31-103 {topic}"
    8. "{topic} Loi sur les valeurs mobilières"
    """
    openai_key = os.getenv("OPENAI_API_KEY")
    if not openai_key:
        raise ValueError("OPENAI_API_KEY not set in environment")
    
    client = OpenAI(api_key=openai_key)
    
    # Get priority domains from config
    priority_domains = []
    if "priority_sources" in course_config:
        for tier in ["tier_a", "tier_b"]:
            if tier in course_config["priority_sources"]:
                for source in course_config["priority_sources"][tier]:
                    domain = source.get("domain", "").replace("www.", "")
                    if domain:
                        priority_domains.append(domain)
    
    element_id = element.get("element_id", "")
    title = element.get("title", "")
    description = element.get("description", "")
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    cognitive_level = element.get("cognitive_level", "")
    
    is_regulatory = is_regulatory_element(element)

    # Build sub_points text (limit to avoid token limits)
    sub_points_text = ""
    if sub_points:
        sub_points_list = sub_points[:15]  # Limit to first 15 sub-points
        sub_points_text = "\n".join([f"- {sp}" for sp in sub_points_list])
        if len(sub_points) > 15:
            sub_points_text += f"\n... (and {len(sub_points) - 15} more sub-points)"
    
    regulatory_instruction = (
        "Target regulatory sources (CIRO, OCRI, AMF, ACVM/CSA) for authoritative content."
        if is_regulatory else
        "Target authoritative macro/education sources (Banque du Canada, Statistique Canada, OSFI, CSI/CFA, university finance departments)."
    )

    prompt = f"""Generate 10-12 high-quality, targeted search queries for finding authoritative sources about this ERCI syllabus element.

IMPORTANT: Quality over quantity. Avoid generic keyword lists. Every query must include concrete, specific concepts from the sub-points or explicit law names.

Element ID: {element_id}
Title: {title}
Description: {description}
Cognitive Level: {cognitive_level}

Sub-points to cover (these are the detailed requirements from the syllabus):
{sub_points_text if sub_points_text else "No sub-points specified"}

Keywords (FR): {', '.join(keywords_fr[:10])}
Keywords (EN): {', '.join(keywords_en[:10])}

Priority domains to target (Tier A sources):
{', '.join(priority_domains[:10])}

IMPORTANT: Generate queries that will help find sources covering ALL the sub-points listed above. The queries must:
1. Be SPECIFIC and ACTIONABLE - include actual sub-point content, not just keywords
2. {regulatory_instruction}
3. Cover each major sub-point or topic area with detailed queries
4. Use French terminology appropriate for Canadian securities regulation
5. Include specific regulatory references (Règlement 31-103, RUIM, etc.)
6. Vary in specificity (broad concepts + specific regulations + exact requirements)
7. Avoid single-term or keyword-only queries

Query patterns to use (make them SPECIFIC):
1. Specific sub-point queries: "[exact sub-point text] courtier en placement Canada"
2. Regulatory with topic: "Règlement 31-103 [specific requirement from sub-points]"
3. Concept + requirement: "[concept] [specific requirement] courtier en placement"
4. Definition + context: "[acronym] définition [specific context from sub-points] réglementation Canada"
5. Guide/PDF with topic: "[concept] OCRI guide PDF [specific topic]", "[concept] CIRO document [requirement]"
6. Exact requirements: "[specific requirement from sub-points] exigences courtier Canada"

CRITICAL: Make queries SPECIFIC by incorporating actual sub-point content, not just generic keywords.
For example, instead of "ACVM mandat", use "ACVM mandat territoire compétence approbation prospectus financement".

Return ONLY a JSON object with a "queries" key containing an array of query strings:
{{
  "queries": ["query 1", "query 2", ...]
}}

Return ONLY valid JSON, no markdown, no explanation outside JSON.
"""
    
    # Validate model before API call
    model = check_model_before_api_call("gpt-5-mini", SCRIPT_NAME)
    
    # GPT-5-mini doesn't support custom temperature, so we omit it
    # Also ensure we're using the correct API parameters
    api_params = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a search query generator. Generate diverse, targeted French search queries for Canadian securities regulation. Return only valid JSON with a 'queries' key containing an array of strings."},
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "max_completion_tokens": 4000  # Increased to handle reasoning tokens + actual content
    }
    
    # Only add temperature for non-GPT-5-mini models
    if "gpt-5-mini" not in model.lower():
        api_params["temperature"] = 0.7  # Some creativity for query variety
    
    try:
        response = client.chat.completions.create(**api_params)
        
        # Check if response is valid
        if not response or not response.choices:
            print(f"  WARNING: Invalid API response (no choices), using fallback", file=sys.stderr)
            return build_specific_fallback_queries(element, priority_domains)
        
        if not response.choices[0].message:
            print(f"  WARNING: Invalid API response (no message), using fallback", file=sys.stderr)
            return build_specific_fallback_queries(element, priority_domains)
        
        result_text = response.choices[0].message.content
        
        # Check finish reason
        finish_reason = response.choices[0].finish_reason if response.choices[0].finish_reason else "unknown"
        if finish_reason == "length":
            print(f"  WARNING: Response truncated (hit token limit), may be incomplete", file=sys.stderr)
        
        # Check if response is empty or None
        if not result_text or not result_text.strip():
            print(f"  WARNING: Empty API response (finish_reason={finish_reason}), using fallback", file=sys.stderr)
            if hasattr(response, 'usage'):
                print(f"  Usage: {response.usage.completion_tokens} completion tokens, {response.usage.prompt_tokens} prompt tokens", file=sys.stderr)
            return build_specific_fallback_queries(element, priority_domains)
        
        # Try to extract JSON from response (might have markdown code blocks)
        result_text = result_text.strip()
        
        # Remove markdown code blocks if present
        if result_text.startswith("```json"):
            result_text = result_text[7:]  # Remove ```json
        if result_text.startswith("```"):
            result_text = result_text[3:]  # Remove ```
        if result_text.endswith("```"):
            result_text = result_text[:-3]  # Remove closing ```
        result_text = result_text.strip()
        
        # Try to parse JSON
        try:
            parsed = json.loads(result_text)
        except json.JSONDecodeError as e:
            # Try to find JSON object in the response
            json_start = result_text.find('{')
            json_end = result_text.rfind('}') + 1
            if json_start >= 0 and json_end > json_start:
                try:
                    parsed = json.loads(result_text[json_start:json_end])
                except:
                    print(f"  WARNING: Failed to parse AI response JSON: {e}", file=sys.stderr)
                    print(f"  Response preview: {result_text[:200]}", file=sys.stderr)
                    return build_specific_fallback_queries(element, priority_domains)
            else:
                print(f"  WARNING: No valid JSON found in response: {e}", file=sys.stderr)
                print(f"  Response preview: {result_text[:200]}", file=sys.stderr)
                return build_specific_fallback_queries(element, priority_domains)
        
        # Extract queries from parsed JSON
        if isinstance(parsed, dict):
            queries = parsed.get("queries", parsed.get("query", parsed.get("queries_list", [])))
        elif isinstance(parsed, list):
            queries = parsed
        else:
            queries = []
        
        # Ensure queries is a list
        if not isinstance(queries, list):
            queries = []
        
        # Validate and clean queries
        queries = validate_queries(queries, element, priority_domains)
        
        # Ensure we have 10-15 queries
        if len(queries) < 10:
            additional = generate_additional_queries(element, priority_domains)
            existing_lower = [q.lower().strip() for q in queries]
            sub_points = normalize_sub_points(element.get("sub_points", []))
            keywords_fr = element.get("keywords_fr", [])
            keywords_en = element.get("keywords_en", [])
            anchors = [sp for sp in sub_points if isinstance(sp, str)]
            anchors.extend([kw for kw in keywords_fr if isinstance(kw, str)])
            anchors.extend([kw for kw in keywords_en if isinstance(kw, str)])
            anchors.extend(["Loi sur les banques", "Bank Act", "partie XII", "faillite", "insolvabilité", "courtiers en valeurs mobilières", "services financiers", "investment dealers"])
            for add_q in additional:
                if len(queries) >= 15:
                    break
                add_lower = add_q.lower().strip()
                if add_lower not in existing_lower and is_specific_query(add_q, anchors):
                    queries.append(add_q)
                    existing_lower.append(add_lower)
        elif len(queries) > 15:
            queries = queries[:15]

        seed_urls = get_seed_urls(element)
        for seed in seed_urls:
            if seed not in queries:
                queries.insert(0, seed)

        if is_financial_statement_element(element):
            extra_queries = [
                "site:ifrs.org IFRS états financiers structure et présentation",
                "site:iasplus.com IFRS financial statements analysis",
                "site:cfainstitute.org financial statement analysis ratios",
                "site:csi.ca "
                "analyse des états financiers ratios",
                "site:cpacanada.ca analyse états financiers ratios"
            ]
            for extra in extra_queries:
                if extra not in queries:
                    queries.append(extra)
        if is_takeover_disclosure_element(element):
            extra_queries = [
                "site:securities-administrators.ca 62-104 offres publiques d'achat",
                "site:securities-administrators.ca 51-102 information continue",
                "site:lautorite.qc.ca offre publique d'achat obligations",
                "site:amf.gouv.qc.ca offre publique d'achat",
                "site:ocri.ca information continue émetteurs"
            ]
            for extra in extra_queries:
                if extra not in queries:
                    queries.append(extra)
        if is_market_analysis_methods_element(element):
            extra_queries = [
                "site:cfainstitute.org technical analysis indicators",
                "site:cfainstitute.org quantitative methods time series",
                "site:csi.ca analyse fondamentale analyse technique",
                "site:bankofcanada.ca market microstructure",
                "site:bankofcanada.ca market efficiency",
                "site:hec.ca analyse financière méthodes",
                "site:rotman.utoronto.ca market microstructure",
                "site:schulich.yorku.ca financial markets analysis",
                "notes de cours pdf microstructure du marché",
                "notes de cours pdf analyse fondamentale",
                "cours universitaire pdf analyse technique indicateurs",
                "open textbook finance market analysis pdf",
                "open courseware finance time series analysis pdf"
            ]
            for extra in extra_queries:
                if extra not in queries:
                    queries.append(extra)

        return queries[:15]  # Limit to 15
        
    except Exception as e:
        print(f"  WARNING: API call failed: {e}, using fallback", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return build_specific_fallback_queries(element, priority_domains)


def validate_queries(queries: List[str], element: Dict, priority_domains: List[str]) -> List[str]:
    """
    Validate and clean queries:
    - Remove duplicates
    - Ensure French language
    - Check for site-specific queries
    - Remove empty/invalid queries
    """
    validated = []
    seen = set()
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])
    anchors = [sp for sp in sub_points if isinstance(sp, str)]
    anchors.extend([kw for kw in keywords_fr if isinstance(kw, str)])
    anchors.extend([kw for kw in keywords_en if isinstance(kw, str)])
    anchors.extend([
        "Loi sur les banques",
        "Bank Act",
        "partie XII",
        "faillite",
        "insolvabilité",
        "courtiers en valeurs mobilières",
        "services financiers",
        "investment dealers"
    ])
    
    for query in queries:
        if not query or not isinstance(query, str):
            continue
        
        query = query.strip()
        if not query:
            continue
        
        # Check for duplicates (case-insensitive)
        query_lower = query.lower()
        if query_lower in seen:
            continue
        if not is_specific_query(query, anchors):
            continue
        seen.add(query_lower)
        
        validated.append(query)
    
    return validated


def generate_additional_queries(element: Dict, priority_domains: List[str]) -> List[str]:
    """Generate additional queries using pattern-based approach."""
    queries = []
    
    title = element.get("title", "")
    sub_points = normalize_sub_points(element.get("sub_points", []))
    keywords_fr = element.get("keywords_fr", [])
    keywords_en = element.get("keywords_en", [])

    title_lower = title.lower()
    keywords_fr_lower = [kw.lower() for kw in keywords_fr if isinstance(kw, str)]
    keywords_en_lower = [kw.lower() for kw in keywords_en if isinstance(kw, str)]

    has_criminal_code = "code criminel" in title_lower or "criminal code" in title_lower or "code criminel" in " ".join(keywords_fr_lower) or "criminal code" in " ".join(keywords_en_lower)
    has_active_passive = (
        "gestion active" in title_lower
        or "gestion passive" in title_lower
        or "active management" in title_lower
        or "passive management" in title_lower
        or any("gestion active" in kw for kw in keywords_fr_lower)
        or any("gestion passive" in kw for kw in keywords_fr_lower)
    )

    if is_econ_theory_element(element):
        queries.extend([
            "Banque du Canada politique monétaire transmission taux d'intérêt",
            "Banque du Canada inflation cible et taux directeur explication",
            "théorie keynésienne multiplicateur politique budgétaire",
            "monétarisme masse monétaire inflation Canada",
            "offre et demande équilibre du marché prix",
            "courbe des taux d'intérêt détermination facteurs",
            "site:bankofcanada.ca \"taux d'intérêt\" inflation",
            "site:statcan.gc.ca indicateurs macroéconomiques cycle économique"
        ])

    if is_financial_statement_element(element):
        queries.extend([
            "ratios financiers clés liquidité solvabilité rentabilité analyse",
            "analyse du bilan structure financière et risques",
            "analyse du compte de résultat marges et levier opérationnel",
            "analyse du tableau des flux de trésorerie cash flow libre",
            "notes annexes éléments hors bilan et engagements",
            "site:cpacanada.ca états financiers analyse ratios",
            "site:cfainstitute.org financial statement analysis overview"
        ])
    
    # Pattern 1: Site-specific queries with explicit sub-point content
    for domain in priority_domains[:5]:
        for sp in sub_points[:3]:
            queries.append(f"site:{domain} \"{sp}\" courtier en valeurs mobilières")

    # Pattern 2: Law-specific queries
    if has_criminal_code:
        queries.extend([
            "https://laws-lois.justice.gc.ca/PDF/C-46.pdf",
            "site:laws-lois.justice.gc.ca \"Code criminel\" Canada",
            "site:laws-lois.justice.gc.ca \"Criminal Code\" Canada",
            "\"Code criminel\" \"délit d’initié\" sanctions Canada",
            "\"Criminal Code\" insider trading penalties Canada"
        ])
    else:
        queries.extend([
            "site:laws-lois.justice.gc.ca \"Loi sur les banques\" objectifs",
            "site:laws-lois.justice.gc.ca \"Loi sur la faillite et l'insolvabilité\" \"partie XII\"",
            "\"incidence de la Loi sur les banques\" \"services financiers\" Canada",
            "\"Partie XII\" \"courtiers en valeurs mobilières\" procédures de faillite"
        ])

    if has_active_passive:
        queries.extend([
            "site:cfa.org \"active management\" \"fixed income\"",
            "site:cfa.org \"passive management\" \"equity\" index",
            "site:csi.ca \"gestion active\" \"gestion passive\" portefeuille",
            "\"gestion active\" et \"gestion passive\" obligations Canada"
        ])

    if is_benchmark_element(element):
        queries.extend([
            "site:msci.com \"index methodology\" equity",
            "site:spglobal.com \"S&P\" index methodology",
            "site:ftserussell.com \"index methodology\"",
            "site:ice.com \"BofA\" bond index methodology"
        ])

    combined_text = " ".join([title_lower] + keywords_fr_lower + keywords_en_lower)
    if any(term in combined_text for term in CROSS_BORDER_TERMS):
        queries.extend([
            "site:canada.ca FATCA obligations institutions financieres Canada",
            "site:canada.ca CRS norme commune de declaration obligations",
            "site:irs.gov \"Form W-9\" instructions",
            "site:irs.gov \"Form W-8BEN\" instructions",
            "site:sec.gov cross-border investment adviser obligations"
        ])

    # Pattern 3: Impact on dealers and financial services
    for keyword in keywords_fr[:3]:
        queries.append(f"\"{keyword}\" incidence sur les courtiers en valeurs mobilières Canada")
    for keyword in keywords_en[:2]:
        queries.append(f"\"{keyword}\" impact on investment dealers Canada")
    
    return queries


def generate_queries_fallback(element: Dict, priority_domains: List[str]) -> List[str]:
    """Fallback query generation using simple patterns."""
    return build_specific_fallback_queries(element, priority_domains)


def main():
    ensure_utf8_output()
    parser = argparse.ArgumentParser(description="Generate search queries for syllabus elements")
    parser.add_argument("--input", required=True, help="Path to syllabus_elements.json")
    parser.add_argument("--output", required=True, help="Output JSON file path")
    parser.add_argument("--course", default="erci", help="Course name")
    parser.add_argument("--element", help="Process only specific element (e.g., '1.1')")
    parser.add_argument("--queries-per-element", type=int, default=10, help="Target number of queries per element (default: 10, max: 12)")
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    output_path = Path(args.output)
    
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)
    
    # Load course config
    course_config_path = core_dir.parent / "courses" / args.course / "config" / "course_config.yaml"
    course_config = {}
    if course_config_path.exists():
        try:
            import yaml
            with open(course_config_path, 'r', encoding='utf-8') as f:
                course_config = yaml.safe_load(f) or {}
        except Exception as e:
            print(f"Warning: Could not load course config: {e}", file=sys.stderr)
    
    # Check for lock file to prevent concurrent execution
    lock_path = get_lock_path(SCRIPT_NAME, output_path.parent)
    lock = LockFile(lock_path, SCRIPT_NAME)
    
    if not lock.acquire():
        print(f"Error: Script already running. Lock file: {lock_path}", file=sys.stderr)
        sys.exit(1)
    
    try:
        # Load syllabus elements
        with open(input_path, 'r', encoding='utf-8') as f:
            syllabus_data = json.load(f)
        
        elements = syllabus_data.get("elements", [])
        
        # Filter to specific element if requested
        if args.element:
            elements = [e for e in elements if e.get("element_id") == args.element]
            if not elements:
                print(f"Error: Element {args.element} not found", file=sys.stderr)
                sys.exit(1)
        
        print(f"Generating queries for {len(elements)} element(s)...")
        
        all_queries = []
        
        for i, element in enumerate(elements, 1):
            element_id = element.get("element_id", "unknown")
            print(f"\n[{i}/{len(elements)}] Element {element_id}: {element.get('title', '')[:60]}...")
            
            try:
                queries = generate_queries_for_element(element, course_config)
                
                # Deduplicate queries for this element (remove exact duplicates)
                seen_queries = set()
                unique_queries = []
                for query in queries:
                    query_lower = query.strip().lower()
                    if query_lower not in seen_queries:
                        seen_queries.add(query_lower)
                        unique_queries.append(query)
                
                if len(queries) != len(unique_queries):
                    print(f"  Deduplicated {len(queries)} queries to {len(unique_queries)} unique")
                queries = unique_queries
                
                for query in queries:
                    all_queries.append({
                        "element_id": element_id,
                        "query": query,
                        "language": "fr",
                        "created_at": datetime.now().isoformat()
                    })
                
                print(f"  Generated {len(queries)} queries")
                
            except Exception as e:
                print(f"  ERROR: Failed to generate queries: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc()
                continue
        
        # Deduplicate all queries across elements (same query text for same element)
        seen_all = {}
        final_queries = []
        for q in all_queries:
            key = (q["element_id"], q["query"].strip().lower())
            if key not in seen_all:
                seen_all[key] = q
                final_queries.append(q)
        
        if len(all_queries) != len(final_queries):
            print(f"\n[INFO] Deduplicated {len(all_queries)} total queries to {len(final_queries)} unique")
        all_queries = final_queries
        
        # Store queries in database (if Supabase available)
        if create_client:
            try:
                supabase_url = os.getenv("SUPABASE_URL")
                supabase_key = os.getenv("SUPABASE_KEY")
                
                if supabase_url and supabase_key:
                    supabase = create_client(supabase_url, supabase_key)
                    
                    # Check for existing queries to avoid duplicates in database
                    existing_query_texts = set()
                    try:
                        existing = supabase.table("search_queries").select("element_id, query").execute()
                        if existing.data:
                            for eq in existing.data:
                                key = (eq.get("element_id", ""), eq.get("query", "").strip().lower())
                                existing_query_texts.add(key)
                            print(f"[INFO] Found {len(existing_query_texts)} existing queries in database")
                    except Exception as e:
                        print(f"[WARNING] Could not check existing queries: {e}", file=sys.stderr)
                    
                    # Store each query in search_queries table (skip if already exists)
                    new_queries_count = 0
                    skipped_db_count = 0
                    for query_entry in all_queries:
                        element_id = query_entry.get("element_id")
                        query_text = query_entry.get("query", "").strip()
                        key = (element_id, query_text.lower())
                        
                        # Skip if already in database
                        if key in existing_query_texts:
                            skipped_db_count += 1
                            continue
                        
                        new_queries_count += 1
                        db_query = {
                            "element_id": element_id,
                            "query": query_text,
                            "language": "fr",
                            "created_at": datetime.now().isoformat()
                        }
                        
                        supabase.table("search_queries").insert(db_query).execute()
                    
                    if skipped_db_count > 0:
                        print(f"[OK] Stored {new_queries_count} new queries in database (skipped {skipped_db_count} duplicates)")
                    else:
                        print(f"[OK] Stored {new_queries_count} queries in database")
            except Exception as e:
                print(f"  Warning: Database storage failed: {e}", file=sys.stderr)
        
        # Save queries to JSON
        output_data = {
            "course": args.course,
            "generated_at": datetime.now().isoformat(),
            "total_queries": len(all_queries),
            "elements_processed": len(elements),
            "queries": all_queries
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"\n[OK] Generated {len(all_queries)} total queries")
        print(f"[OK] Saved to: {output_path}")
        
        # Summary by element
        queries_by_element = {}
        for q in all_queries:
            elem_id = q["element_id"]
            queries_by_element[elem_id] = queries_by_element.get(elem_id, 0) + 1
        
        print(f"\nQueries per element:")
        for elem_id in sorted(queries_by_element.keys()):
            print(f"  {elem_id}: {queries_by_element[elem_id]} queries")
    
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
