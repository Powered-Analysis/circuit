"""Registry of all critique reviewers. Import from here in the dispatcher."""
from app.models.output import ReviewerCategory
from app.reviewers.measurement import MeasurementReviewer
from app.reviewers.dgp import DGPReviewer
from app.reviewers.causality import CausalityReviewer
from app.reviewers.size_and_variance import SizeAndVarianceReviewer
from app.reviewers.missing_data import MissingDataReviewer
from app.reviewers.outliers import OutliersReviewer
from app.reviewers.data_visualization import DataVisualizationReviewer


def build_reviewer_registry():
    return {
        ReviewerCategory.measurement: MeasurementReviewer(),
        ReviewerCategory.dgp: DGPReviewer(),
        ReviewerCategory.causality: CausalityReviewer(),
        ReviewerCategory.size_and_variance: SizeAndVarianceReviewer(),
        ReviewerCategory.missing_data: MissingDataReviewer(),
        ReviewerCategory.outliers: OutliersReviewer(),
        ReviewerCategory.data_visualization: DataVisualizationReviewer(),
    }
