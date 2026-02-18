"""Knowledge base definitions for RAG."""

KNOWLEDGE_BASES = {
    "cloud_best_practices": {
        "description": "Cloud provider best practices and documentation",
        "sources": ["aws_well_architected", "gcp_architecture", "azure_architecture"],
    },
    "security_standards": {
        "description": "Security standards and vulnerability databases",
        "sources": ["owasp_top_10", "cwe_database", "nist_guidelines"],
    },
    "coding_standards": {
        "description": "Coding standards and best practices by language",
        "sources": ["pep8", "google_style_guides", "effective_go"],
    },
}
