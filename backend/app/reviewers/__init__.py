"""Registry of all critique reviewers. Import from here in the dispatcher."""
from app.models.output import ReviewerCategory
from app.reviewers.measurement import MeasurementReviewer
from app.reviewers.selection_bias import SelectionBiasReviewer
from app.reviewers.correlation_causation import CorrelationCausationReviewer
from app.reviewers.small_sample import SmallSampleReviewer
from app.reviewers.missing_data import MissingDataReviewer
from app.reviewers.outliers import OutliersReviewer
from app.reviewers.data_visualization import DataVisualizationReviewer


def build_reviewer_registry():
    return {
        ReviewerCategory.measurement: MeasurementReviewer(),
        ReviewerCategory.selection_bias: SelectionBiasReviewer(),
        ReviewerCategory.correlation_causation: CorrelationCausationReviewer(),
        ReviewerCategory.small_sample_high_variance: SmallSampleReviewer(),
        ReviewerCategory.missing_data: MissingDataReviewer(),
        ReviewerCategory.outliers: OutliersReviewer(),
        ReviewerCategory.data_visualization: DataVisualizationReviewer(),
    }
