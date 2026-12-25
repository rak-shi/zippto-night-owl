
from pathlib import Path
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = PROJECT_DIR / "reports"


def test_required_reports_exist():
    """Check that all major analysis reports were saved."""

    required_files = [
        "data_quality_audit.csv",
        "unit_economics_by_city_hour.csv",
        "experiment_analysis_summary.csv",
        "experiment_statistical_tests.csv",
        "weekly_experiment_analysis.csv",
        "weekly_experiment_lift.csv",
        "cfo_memo.md",
        "ai_judgment.md"
    ]

    for filename in required_files:
        assert (REPORTS_DIR / filename).exists(), (
            f"Missing report: {filename}"
        )


def test_experiment_statistical_results():
    """Validate the saved experiment test results."""

    file_path = (
        REPORTS_DIR / "experiment_statistical_tests.csv"
    )

    df = pd.read_csv(file_path)

    required_columns = {
        "metric",
        "control_mean",
        "free_delivery_mean",
        "difference",
        "ci_lower",
        "ci_upper",
        "p_value"
    }

    assert required_columns.issubset(df.columns)
    assert len(df) >= 4

    assert df["p_value"].between(0, 1).all()


def test_night_frequency_increased():
    """Check that free delivery increased order frequency."""

    df = pd.read_csv(
        REPORTS_DIR / "experiment_statistical_tests.csv"
    )

    row = df[
        df["metric"] == "Night orders per assigned user"
    ]

    assert len(row) == 1

    result = row.iloc[0]

    assert result["difference"] > 0
    assert result["p_value"] < 0.05


def test_variable_contribution_decreased():
    """Check the contribution trade-off."""

    df = pd.read_csv(
        REPORTS_DIR / "experiment_statistical_tests.csv"
    )

    row = df[
        df["metric"]
        == "Variable contribution per assigned user"
    ]

    assert len(row) == 1

    result = row.iloc[0]

    assert result["difference"] < 0
    assert result["p_value"] < 0.05


def test_weekly_lift_report():
    """Validate the weekly free-delivery results."""

    df = pd.read_csv(
        REPORTS_DIR / "weekly_experiment_lift.csv"
    )

    required_columns = {
        "week_start",
        "control",
        "free_delivery",
        "weekly_lift_pct"
    }

    assert required_columns.issubset(df.columns)
    assert len(df) >= 8
    assert df["weekly_lift_pct"].notna().all()


def test_project_documents_are_not_empty():
    """Check final project documentation."""

    documents = [
        "cfo_memo.md",
        "ai_judgment.md"
    ]

    for filename in documents:

        content = (
            REPORTS_DIR / filename
        ).read_text(encoding="utf-8")

        assert len(content.strip()) > 100
