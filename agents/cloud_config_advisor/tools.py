"""Cloud provider-specific tools and utilities."""


def estimate_compute_cost(provider: str, tier: str = "small") -> float:
    """Estimate monthly compute cost for common tiers."""
    costs = {
        "aws": {"small": 25.0, "medium": 75.0, "large": 200.0, "serverless": 15.0},
        "gcp": {"small": 22.0, "medium": 70.0, "large": 190.0, "serverless": 12.0},
        "azure": {"small": 24.0, "medium": 72.0, "large": 195.0, "serverless": 14.0},
    }
    return costs.get(provider, {}).get(tier, 50.0)


def get_provider_services(provider: str, category: str) -> list[dict]:
    """Get recommended services for a category from a provider."""
    services = {
        "aws": {
            "compute": [
                {"name": "ECS Fargate", "purpose": "Container orchestration", "tier": "serverless"},
                {"name": "Lambda", "purpose": "Serverless functions", "tier": "serverless"},
                {"name": "EC2", "purpose": "Virtual machines", "tier": "configurable"},
            ],
            "database": [
                {"name": "RDS PostgreSQL", "purpose": "Relational database", "tier": "managed"},
                {"name": "DynamoDB", "purpose": "NoSQL database", "tier": "serverless"},
                {"name": "ElastiCache", "purpose": "In-memory cache", "tier": "managed"},
            ],
            "storage": [
                {"name": "S3", "purpose": "Object storage", "tier": "serverless"},
                {"name": "EFS", "purpose": "File storage", "tier": "managed"},
            ],
        },
        "gcp": {
            "compute": [
                {"name": "Cloud Run", "purpose": "Container orchestration", "tier": "serverless"},
                {"name": "Cloud Functions", "purpose": "Serverless functions", "tier": "serverless"},
                {"name": "Compute Engine", "purpose": "Virtual machines", "tier": "configurable"},
            ],
            "database": [
                {"name": "Cloud SQL", "purpose": "Relational database", "tier": "managed"},
                {"name": "Firestore", "purpose": "NoSQL database", "tier": "serverless"},
                {"name": "Memorystore", "purpose": "In-memory cache", "tier": "managed"},
            ],
            "storage": [
                {"name": "Cloud Storage", "purpose": "Object storage", "tier": "serverless"},
            ],
        },
        "azure": {
            "compute": [
                {"name": "Container Apps", "purpose": "Container orchestration", "tier": "serverless"},
                {"name": "Azure Functions", "purpose": "Serverless functions", "tier": "serverless"},
                {"name": "Virtual Machines", "purpose": "Virtual machines", "tier": "configurable"},
            ],
            "database": [
                {"name": "Azure Database for PostgreSQL", "purpose": "Relational database", "tier": "managed"},
                {"name": "Cosmos DB", "purpose": "NoSQL database", "tier": "serverless"},
                {"name": "Azure Cache for Redis", "purpose": "In-memory cache", "tier": "managed"},
            ],
            "storage": [
                {"name": "Blob Storage", "purpose": "Object storage", "tier": "serverless"},
            ],
        },
    }
    return services.get(provider, {}).get(category, [])
