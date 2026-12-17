"""Tiny deterministic board fixtures for offline integration work."""

MOCK_POSTINGS = {
    "greenhouse": [{
        "id": "mock-gh-001",
        "title": "Senior Bioprocess Engineer",
        "location": {"name": "Boston, MA, United States"},
        "departments": [{"name": "Process Development"}],
        "absolute_url": "https://jobs.example.test/greenhouse/mock-gh-001",
        "first_published": "2026-11-01T12:00:00Z",
        "content": "Mock posting. Requirements: 5 years bioprocess experience.",
        "mock_normalized": {
            "city": "Boston", "state": "MA", "country": "United States",
            "remote_type": "onsite", "seniority": "Senior",
            "requirements": [{
                "text": "5 years bioprocess experience",
                "importance": "essential",
                "theme": "experience"
            }]
        }
    }],
    "lever": [{
        "id": "mock-lever-001",
        "text": "Director, Clinical Operations",
        "categories": {
            "location": "Remote - United States",
            "department": "Clinical",
            "team": "Clinical Operations",
            "commitment": "Full-time"
        },
        "createdAt": 1793534400000,
        "hostedUrl": "https://jobs.example.test/lever/mock-lever-001",
        "descriptionPlain": "Mock posting. Requirements: clinical trial leadership.",
        "salaryRange": {
            "min": 150000,
            "max": 190000,
            "currency": "USD",
            "interval": "per year"
        },
        "workplaceType": "remote",
        "mock_normalized": {
            "remote_type": "remote", "seniority": "Executive",
            "requirements": [{
                "text": "Clinical trial leadership",
                "importance": "essential",
                "theme": "leadership"
            }]
        }
    }],
    "ashby": [{
        "id": "mock-ashby-001",
        "title": "Principal Quality Systems Lead",
        "location": "Hybrid - Cambridge, MA",
        "department": "Quality",
        "team": "Quality Systems",
        "employmentType": "FullTime",
        "publishedAt": "2026-11-03T09:00:00Z",
        "jobUrl": "https://jobs.example.test/ashby/mock-ashby-001",
        "descriptionPlain": "Mock posting. Requirements: quality systems experience.",
        "isListed": True,
        "workplaceType": "Hybrid",
        "compensation": {
            "scrapeableCompensationSalarySummary": "$170,000–$220,000 USD"
        },
        "mock_normalized": {
            "city": "Cambridge", "state": "MA", "country": "United States",
            "remote_type": "hybrid", "seniority": "Principal",
            "requirements": [{
                "text": "Quality systems experience",
                "importance": "essential",
                "theme": "quality"
            }]
        }
    }]
}
