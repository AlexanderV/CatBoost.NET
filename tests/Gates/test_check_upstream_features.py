"""GATE-FEATREG-001: registry/inventory_upstream_features.py and check_upstream_features.py.

Every case runs on a small synthetic upstream tree and a temporary repository root; the real
registries and the real upstream sources are never touched.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECK = REPO / "tests" / "Gates" / "check_upstream_features.py"
INVENTORY = REPO / "registry" / "inventory_upstream_features.py"
SHA = "b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084"
REGISTRY = "registry/upstream-features.json"
EXCLUSIONS = "registry/feature-exclusions.json"
TESTS = "registry/upstream-tests.json"
REQUIRED = ("id", "kind", "scope", "name", "key", "aliases", "source", "csharp_counterpart",
            "platform", "upstream_tests", "tests", "status", "acceptance_criterion",
            "not_feature_reason", "notes")
EXCLUSION_REQUIRED = ("name", "binding", "source", "reason", "status", "approval")
ID_PATTERN = re.compile(r"^[A-Z][A-Z0-9]*-[A-Z][A-Z0-9]*-[0-9]{3}$")
VIOLATION = re.compile(r"^violation: ([a-z-]+): (\S+)(?: (\S+))?$")

OPTIONS = "catboost/private/libs/options/"
PLAIN = OPTIONS + "plain_options_helper.cpp"
TEXT = OPTIONS + "text_processing_options.cpp"
EMBEDDING = OPTIONS + "embedding_processing_options.cpp"
METRIC_OPTIONS = OPTIONS + "metric_options.h"
ENUMS = OPTIONS + "enums.h"
BIND = "catboost/private/libs/app_helpers/bind_options.cpp"
ROC = "catboost/app/mode_roc.cpp"
MAIN = "catboost/app/main.cpp"
METADATA = "catboost/app/mode_metadata.cpp"
METRIC = "catboost/libs/metrics/metric.cpp"
CACHING = "catboost/libs/metrics/caching_metric.cpp"
PYTHON = "catboost/python-package/catboost/"
CORE = PYTHON + "core.py"
MODEL_ENUMS = "catboost/libs/model/enums.h"
COLUMN = "catboost/libs/column_description/column.h"
C_API = "catboost/libs/model_interface/c_api.h"
WRAPPER = "catboost/libs/model_interface/wrapped_calcer.h"
TRAIN_API = "catboost/libs/train_interface/catboost_api.h"
R_FILE = "catboost/R-package/R/catboost.R"
SPARK = ("catboost/spark/catboost4j-spark/core/src/main/scala/ai/catboost/spark/params/"
         "TrainingParams.scala")
JVM = "catboost/jvm-packages/catboost4j-prediction/src/main/java/ai/catboost/CatBoostModel.java"
CONCEPTS = "catboost/docs/en/concepts/"
INIT = PYTHON + "__init__.py"
PYX = PYTHON + "_catboost.pyx"
UTILS = PYTHON + "utils.py"
LOSS = OPTIONS + "loss_description.cpp"
YETIRANK = "catboost/private/libs/algo/yetirank_helpers.cpp"
LOADERS = "catboost/libs/data/loaders.cpp"
INPUT_DOC = CONCEPTS + "input-data_custom-borders.md"
OUTPUT_DOC = CONCEPTS + "output-data_roc-curve-points.md"

TREE = {
    PLAIN: """
static void CopyOption(const NJson::TJsonValue& options, const TStringBuf key) {
}

void NCatboostOptions::PlainJsonToOptions(const NJson::TJsonValue& plainOptions) {
    if (plainOptions.Has("loss_function")) {
        ref = LossDescriptionToJson(plainOptions["loss_function"].GetStringSafe());
        seenKeys.insert("loss_function");
    }
    CopyOption(plainOptions, "iterations", &boostingOptions, &seenKeys);
    CopyOption(plainOptions, "learning_rate", &boostingOptions, &seenKeys);
    // CopyOption(plainOptions, "commented_out", &boostingOptions, &seenKeys);
    CopyOptionWithNewKey(plainOptions, "od_wait", "wait_iterations", &odConfig, &seenKeys);
    CopyCtrDescription(
        plainOptions,
        "simple_ctr", "simple_ctrs", &ctrOptions, &seenKeys);
    CopyOption(plainOptions, "per_object_feature_penalties", &penalties, &seenKeys);
    ParseTextProcessingOptionsFromPlainJson(plainOptions, &textOptions, &seenKeys);
    ParseEmbeddingProcessingOptionsFromPlainJson(plainOptions, &embeddingOptions, &seenKeys);
}

void NCatboostOptions::ConvertOptionsToPlainJson(const NJson::TJsonValue& options) {
    CopyOption(treeOptions, "reverse_only", &plainOptionsJson, &seenKeys);
}
""",
    TEXT: """
void NCatboostOptions::ParseTextProcessingOptionsFromPlainJson(
    const NJson::TJsonValue& plainOptions) {
    const TString textProcessingOptionName = "text_processing";
    const TString tokenizersOptionName = "tokenizers";
}
""",
    EMBEDDING: """
void NCatboostOptions::ParseEmbeddingProcessingOptionsFromPlainJson(
    const NJson::TJsonValue& plainOptions) {
    const TString featureCalcersOptionName = "embedding_calcers";
}
""",
    METRIC_OPTIONS: """
struct TMetricOptions {
    static constexpr char PREDICTION_BORDER_PARAM[] = "proba_border";
};
""",
    ENUMS: """
#pragma once

enum class ELossFunction {
    Logloss,
    AUC,
    YetiRank
};

enum class EGrowPolicy {
    SymmetricTree,
    /* Commented, */
    Lossguide // grows leaf by leaf, Ignored
};

enum EErrorType {
    PerObjectError
};

namespace NCB {
    enum class ERawTargetType : ui32 {
        Boolean = 0
    };
}
""",
    BIND: """
static void Bind(NLastGetopt::TOpts* parser) {
    parser->AddLongOption('f', "learn-set", "learn set path")
        .RequiredArgument("PATH");
    parser->AddLongOption("custom-metric", description)
        .AddLongName("custom-loss")
        .RequiredArgument("string");
    parser->AddLongOption(
       "hosts-already-contain-loaded-data",
       "data has already been loaded")
       .NoArgument();
    parser->AddCharOption('T', "worker thread count")
        .AddLongName("thread-count")
        .RequiredArgument("count");
}
""",
    ROC: """
int mode_roc(int argc, const char** argv) {
    parser.AddLongOption('T', "thread-count", "worker thread count");
    parser.AddLongOption("output-path");
}
""",
    MAIN: """
int main(int argc, const char** argv) {
    modChooser.AddMode("fit", mode_fit, "train a model");
    modChooser.AddMode("calc", mode_calc, "perform model inference");
    modChooser.AddMode("metadata", mode_metadata, "get/set metainfo");
}
""",
    METADATA: """
int mode_metadata(int argc, const char* argv[]) {
    modChooser.AddMode("set", set_key, "set model property");
    modChooser.AddMode("get", get_keys, "get model property");
}
""",
    METRIC: """
TVector<THolder<IMetric>> TLqMetric::Create(const TMetricConfig& config) {
    config.ValidParams->insert("q");
}

TVector<TParamSet> TLqMetric::ValidParamSets() {
    return {
        TParamSet{
            {
                TParamInfo{"use_weights", false, true},
                TParamInfo{"q", true, {}}
            },
            ""
        }
    };
}

TVector<THolder<IMetric>> TCombinationLoss::Create(const TMetricConfig& config) {
    config.ValidParams->insert(GetCombinationLossKey(idx));
    config.ValidParams->insert(GetCombinationWeightKey(idx));
}

static TVector<THolder<IMetric>> CreateMetric(ELossFunction metric) {
    TSet<TString> validParams;
    validParams.insert(NCatboostOptions::TMetricOptions::PREDICTION_BORDER_PARAM);
    validParams.insert("hints");
}

TVector<TParamSet> TCrossEntropyMetric::ValidParamSets() {
    return {
        TParamSet{
            {
                TParamInfo{"use_weights", false, true}
            },
            ""
        }
    };
}

TVector<TParamSet> TAUCMetric::ValidParamSets() {
    return {
        TParamSet{
            {
                TParamInfo{"use_weights", false, false}
            },
            ""
        },
        TParamSet{
            {
                TParamInfo{"type", false, "Mu"}
            },
            "Multiclass"
        }
    };
}

static bool IsSkipInMetricsParamsExport(ELossFunction lossFunction) {
    switch (lossFunction) {
        case ELossFunction::YetiRank:
            // objectives, cannot be used as metrics
            return true;
        default:
            return false;
    }
}

TVector<TParamSet> ValidParamSets(ELossFunction metric) {
    switch (metric) {
        case ELossFunction::Logloss:
            return TCrossEntropyMetric::ValidParamSets();
        case ELossFunction::AUC:
            return TAUCMetric::ValidParamSets();
        case ELossFunction::YetiRank:
            return {};
    }
}
""",
    CACHING: """
TVector<THolder<IMetric>> TKappaMetric::Create(const TMetricConfig& config) {
    config.ValidParams->insert("border");
}

TVector<THolder<IMetric>> CreateCachingMetrics(const TMetricConfig& config) {
    switch(config.Metric) {
        case ELossFunction::TotalF1: {
            config.ValidParams->insert("average");
        }
    }
}
""",
    CORE: """
class _CatBoostBase(object):
    def get_metadata(self):
        pass

    def _hidden(self):
        pass


class _Unused(object):
    def ignored(self):
        pass


class Pool(_PoolBase):
    def __init__(self, data, label=None):
        pass

    def slice(self, rindex):
        pass

    @property
    def shape(self):
        pass


class CatBoost(_CatBoostBase):
    def __init__(self, params=None):
        pass


class CatBoostClassifier(CatBoost):
    def __init__(
        self,
        iterations=None,
        learning_rate=None,
        eta=None,
        objective=None,
        scale_pos_weight=None,
    ):
        pass


class CatBoostRegressor(CatBoost):
    def __init__(self, depth=None):
        pass


class CatBoostRanker(CatBoost):
    def __init__(self, max_depth=None):
        pass


is_maximizable_metric = _catboost.is_maximizable_metric
_cv = _catboost._cv


def train(pool=None, params=None, num_boost_round=None, dtrain=None, iterations=None,
          evals=None, eval_set=None):
    def inner(not_public):
        pass

    if dtrain is not None:
        if pool is None:
            pool = dtrain
    if num_boost_round is not None:
        iterations = num_boost_round
    if evals is not None:
        eval_set = evals
    local_name = pool


def cv(pool=None, fold_count=None, nfold=None, seed=None, partition_random_seed=0, **kwargs):
    if seed is not None:
        partition_random_seed = seed
    if nfold is None and fold_count is None:
        fold_count = 3
    elif fold_count is None:
        fold_count = nfold


def _process_verbose(verbose=None, verbose_eval=None, silent=None):
    if silent is not None:
        verbose = not silent
    elif verbose_eval is not None:
        verbose = verbose_eval


def _process_synonyms_groups(params):
    _process_synonyms_group(['learning_rate', 'eta'], params)
    _process_synonyms_group(['iterations', 'num_boost_round'], params)
    _process_synonyms_group(['depth', 'max_depth'], params)


def _process_synonyms(params):
    if 'objective' in params:
        params['loss_function'] = params['objective']
        del params['objective']
""",
    UTILS: """
def create_cd(label=None):
    pass


def sum_models(models, weights=None):
    pass


def save_model(export_parameters=None, *args, **kwargs):
    pass


def get_object_importance(top_size=-1, type='Average', ostr_type=None):
    if ostr_type is not None:
        type = ostr_type


def _private_function(secret_argument):
    pass
""",
    INIT: """
from .core import (
    Pool, CatBoost, FeaturesData, CatBoostError, train
)  # noqa
from .version import VERSION as __version__  # noqa
__all__ = [
    'Pool', 'CatBoost', 'FeaturesData', 'CatBoostError', 'CatboostError',
    'train', '_private_export'
]

# API compatibility alias.
CatboostError = CatBoostError

try:
    from .widget import MetricVisualizer  # noqa
    __all__.extend(['MetricVisualizer'])
except Exception:
    pass
""",
    PYX: """
class CatBoostError(Exception):
    pass


class FeaturesData(object):
    def __init__(self, num_feature_data=None):
        pass

    def get_object_count(self):
        pass

    def _check(self, hidden_argument):
        pass


class NotExported(object):
    def not_exported(self, not_exported_argument):
        pass


cdef class _Hidden:
    def hidden(self):
        pass
""",
    LOSS: """
int NCatboostOptions::GetYetiRankPermutations(const TLossDescription& lossFunctionConfig) {
    return GetParamOrDefault(lossFunctionConfig, "permutations", 10);
}

double NCatboostOptions::GetLqParam(const TLossDescription& lossFunctionConfig) {
    const auto& lossParams = lossFunctionConfig.GetLossParamsMap();
    CB_ENSURE(lossParams.contains("q"), "q is mandatory");
    // return GetParamOrDefault(lossFunctionConfig, "commented_out", 1);
    return FromString<double>(lossParams.at("q"));
}

void Other(const NJson::TJsonValue& options) {
    options.contains("not_a_loss_param");
}
""",
    YETIRANK: """
void Configure(const NCatboostOptions::TLossDescription& lossDescription, const TConfig& config) {
    const auto& params = lossDescription.GetLossParamsMap();
    if (auto it = params.find("mode"); it != params.end()) {
    }
    NumNeighbors = NCatboostOptions::GetParamOrDefault(params, "num_neighbors", 1);
    CB_ENSURE(config.GetParamsMap().contains("beta"), "beta is mandatory");
    const double nu = NCatboostOptions::GetParamOrDefault(config.GetParamsMap(), "nu", 0.01);
}
""",
    LOADERS: """
namespace {
    TDatasetLoaderFactory::TRegistrator<TCBDsvDataLoader> DefDataLoaderReg("");
    TDatasetLoaderFactory::TRegistrator<TCBDsvDataLoader> CBDsvDataLoaderReg("dsv");
    TDatasetLoaderFactory::TRegistrator<TLibSvmDataLoader> LibSvmDataLoaderReg("libsvm");
    NCB::TDatasetLoaderFactory::TRegistrator<NCB::TCBQuantizedDataLoader>
        CBQuantizedDataLoaderReg("quantized");
    // TDatasetLoaderFactory::TRegistrator<TCBDsvDataLoader> OldReg("commented");
    TLineDataReaderFactory::TRegistrator<TFileLineDataReader> LineReaderReg("plumbing");
    TPairsDataLoaderFactory::TRegistrator<TDsvFlatPairsLoader> DsvFlatPairsReg("dsv-flat");
    TBaselineReaderFactory::TRegistrator<TDsvBaselineReader> DsvBaselineReaderReg("dsv");
}
""",
    INPUT_DOC: "# Custom borders\n",
    OUTPUT_DOC: "# ROC curve points\n",
    PYTHON + "eval/catboost_evaluation.py": (
        "class CatboostEvaluation(object):\n    def eval_features(self):\n        pass\n"),
    PYTHON + "_private_module.py": "def not_public():\n    pass\n",
    CONCEPTS + "loss-functions.md": "# Loss functions\n",
    CONCEPTS + "python-reference_pool.md": "# Pool\n",
    "catboost/docs/en/references/not-a-concept.md": "# Reference\n",
    MODEL_ENUMS: """
enum class EModelType {
    CatboostBinary /* "CatboostBinary", "cbm", "catboost" */,
    Json           /* "Json", "json"       */
};
""",
    COLUMN: """
enum class EColumn {
    Num,
    Categ,
    Label
};

inline bool IsFactorColumn(EColumn column) {
    return column == EColumn::Num;
}
""",
    "catboost/CMakeLists.txt": "\n",
    "catboost/CMakeLists.linux-x86_64.txt": "\n",
    "catboost/libs/model/CMakeLists.linux-x86_64.txt": "\n",
    "catboost/libs/model/CMakeLists.windows-x86_64-cuda.txt": "\n",
    C_API: """
#if defined(_WIN32)
#define CATBOOST_API __declspec(dllexport)
#else
#define CATBOOST_API
#endif

typedef void ModelCalcerHandle;

CATBOOST_API ModelCalcerHandle* ModelCalcerCreate();

CATBOOST_API bool LoadFullModelFromFile(
    ModelCalcerHandle* modelHandle,
    const char* filename);

// CATBOOST_API bool Removed();
""",
    TRAIN_API: """
#define CATBOOST_API

CATBOOST_API void FreeHandle(ResultHandle* modelHandle);

CATBOOST_API bool TrainCatBoost(const struct TDataSet* train,
                                ResultHandle* handle);
""",
    WRAPPER: """
class ModelCalcerWrapper {
public:
    ModelCalcerWrapper() {
        CalcerHolder = ModelCalcerCreate();
    }

    explicit ModelCalcerWrapper(const std::string& filename) {
    }

    ~ModelCalcerWrapper() {
    }

    double CalcFlat(const std::vector<float>& features) const {
        if (!CalcModelPredictionFlat()) {
            throw std::runtime_error(GetErrorString());
        }
        return 0.0;
    }

    std::vector<double> Calc(
        const std::vector<float>& floatFeatures) const {
        return {};
    }

    std::vector<double> Calc(const std::vector<std::string>& catFeatures) const {
        return {};
    }

private:
    void Hidden() {
    }
};
""",
    R_FILE: """
#' @param learn_pool The dataset used for training.
#' @param params The list of parameters.
#' \\itemize{
#'   \\item Common parameters
#'   \\itemize{
#'     \\item iterations
#'
#'       The maximum number of trees.
#'         \\item 'Logloss'
#'         \\item alpha - a coefficient
#'     \\item r_only_option
#'   }
#' }
catboost.train <- function(learn_pool, params = list()) {
}

catboost.from_matrix <- function(float_and_cat_features_data, label = NULL,
                                 pairs_path = "", delimiter = ",", ...) {
  helper <- function(nested_only) {
  }
}

catboost.caret$grid <- function(x_values) {
}

catboost.shrink <- function(f) {
}

catboost.get_object_importance <- function(top_size = -1, ostr_type = NULL, weights = c(1, 2),
                                           models, export_parameters, Lossguide, cbm,
                                           average, q) {
}
""",
    SPARK: """
trait TrainingParamsTrait {
  final val learningRate: FloatParam = new FloatParam(
    this, "learningRate", "The learning rate.")

  final val sparkPartitionCount: IntParam = new IntParam(
    this, "sparkPartitionCount", "The number of partitions.")
}
""",
    JVM: """
public class CatBoostModel {
    public double[] predict(final float @Nullable [] numericFeatures,
                            final @NotNull String[] catFeatures) {
        return null;
    }

    private void hidden(int secret) {
    }
}
""",
}

PYTHON_FEATURES = (
    "catboost.core.Pool", "catboost.core.Pool.slice", "catboost.core.Pool.shape",
    "catboost.core.CatBoost", "catboost.core.CatBoostClassifier",
    "catboost.core.CatBoostRegressor", "catboost.core.CatBoostRanker", "catboost.core.train",
    "catboost.core.cv", "catboost.core._CatBoostBase.get_metadata", "catboost.utils.create_cd",
    "catboost.eval.catboost_evaluation.CatboostEvaluation",
    "catboost.eval.catboost_evaluation.CatboostEvaluation.eval_features",
    "catboost.utils.sum_models", "catboost.utils.save_model",
    "catboost.utils.get_object_importance",
    # public names without a .py definition
    "catboost.FeaturesData", "catboost.FeaturesData.get_object_count", "catboost.CatBoostError",
    "catboost.CatboostError", "catboost.MetricVisualizer", "catboost.core.is_maximizable_metric",
    # generated metric classes
    "catboost.metrics.Logloss", "catboost.metrics.AUC", "catboost.metrics.AUCMulticlass",
)


def keys(prefix: str, *names: str) -> set:
    return {f"{prefix}:{name}" for name in names}


EXPECTED_KEYS = (
    keys("feature:python", *PYTHON_FEATURES)
    | keys("feature:docs", "loss-functions", "python-reference_pool",
           "input-data_custom-borders", "output-data_roc-curve-points")
    | keys("parameter:metric", "TCrossEntropyMetric.use_weights", "TAUCMetric.use_weights",
           "TAUCMetric.type", "loss.permutations", "loss.q", "loss.mode", "loss.num_neighbors",
           "loss.beta", "loss.nu")
    | keys("parameter:python", "data", "label", "rindex", "models", "weights",
           "export_parameters", "top_size", "type", "num_feature_data", "eval_set",
           "partition_random_seed", "verbose")
    | keys("format:dataset", "dsv", "libsvm", "quantized")
    | keys("format:pairs", "dsv-flat")
    | keys("format:baseline", "dsv")
    | keys("format:file", "input-data_custom-borders", "output-data_roc-curve-points")
    | keys("algorithm:ELossFunction", "Logloss", "AUC", "YetiRank")
    | keys("parameter:training", "loss_function", "iterations", "learning_rate", "od_wait",
           "simple_ctr", "per_object_feature_penalties", "text_processing", "tokenizers",
           "embedding_calcers")
    | keys("parameter:cli", "learn-set", "custom-metric", "hosts-already-contain-loaded-data",
           "thread-count", "output-path")
    | keys("parameter:metric", "TLqMetric.q", "TLqMetric.use_weights", "TCombinationLoss.loss",
           "TCombinationLoss.weight", "TKappaMetric.border", "TotalF1.average",
           "common.proba_border", "common.hints")
    | keys("parameter:python", "params", "iterations", "learning_rate", "scale_pos_weight",
           "depth", "pool", "fold_count", "loss_function")
    | keys("format:model", "CatboostBinary", "Json")
    | keys("format:column", "Num", "Categ", "Label")
    | keys("algorithm:EGrowPolicy", "SymmetricTree", "Lossguide")
    | keys("algorithm:EErrorType", "PerObjectError")
    | keys("algorithm:ERawTargetType", "Boolean")
    | keys("platform:cmake", "linux-x86_64", "windows-x86_64-cuda")
    | keys("operation:c-api-model", "ModelCalcerCreate", "LoadFullModelFromFile")
    | keys("operation:c-api-train", "FreeHandle", "TrainCatBoost")
    | keys("operation:cpp-api", "CalcFlat", "Calc")
    | keys("operation:cli", "fit", "calc", "metadata", "metadata.set", "metadata.get")
)

EXPECTED_ALIASES = {
    "parameter:cli:learn-set": ["-f"],
    "parameter:cli:custom-metric": ["custom-loss"],
    "parameter:cli:thread-count": ["-T"],
    "parameter:python:learning_rate": ["eta"],
    "parameter:python:iterations": ["num_boost_round"],
    "parameter:python:depth": ["max_depth"],
    "parameter:python:loss_function": ["objective"],
    "parameter:python:pool": ["dtrain"],
    "parameter:python:eval_set": ["evals"],
    "parameter:python:fold_count": ["nfold"],
    "parameter:python:partition_random_seed": ["seed"],
    "parameter:python:verbose": ["silent", "verbose_eval"],
    "parameter:python:type": ["ostr_type"],
    "format:model:CatboostBinary": ["catboost", "cbm"],
    "format:model:Json": ["json"],
}

# one record per kind and scope list, for the removal tests
VICTIMS = (
    "feature:python:catboost.core.Pool.slice",
    "feature:docs:loss-functions",
    "parameter:training:od_wait",
    "parameter:cli:output-path",
    "parameter:metric:TLqMetric.q",
    "parameter:python:fold_count",
    "format:model:Json",
    "format:column:Categ",
    "algorithm:EGrowPolicy:Lossguide",
    "platform:cmake:windows-x86_64-cuda",
    "operation:c-api-model:LoadFullModelFromFile",
    "operation:c-api-train:TrainCatBoost",
    "operation:cpp-api:CalcFlat",
    "operation:cli:metadata.get",
    "feature:python:catboost.FeaturesData.get_object_count",
    "feature:python:catboost.metrics.AUCMulticlass",
    "parameter:metric:loss.num_neighbors",
    "parameter:python:top_size",
    "format:dataset:libsvm",
    "format:pairs:dsv-flat",
    "format:baseline:dsv",
    "format:file:input-data_custom-borders",
)

# binding, name, source file: parameters of R, Spark and JVM that the core does not have
EXCLUDED = (
    ("r", "learn_pool", R_FILE),
    ("r", "r_only_option", R_FILE),
    ("spark", "sparkPartitionCount", SPARK),
    ("jvm", "numericFeatures", JVM),
    ("jvm", "catFeatures", JVM),
    ("r", "float_and_cat_features_data", R_FILE),
    ("r", "pairs_path", R_FILE),
    ("r", "delimiter", R_FILE),
    ("r", "x_values", R_FILE),
    # equals only the short CLI flag -f
    ("r", "f", R_FILE),
)

# present in the Python package, an algorithm, a format alias or a metric parameter
NOT_EXCLUDABLE = ("top_size", "weights", "models", "export_parameters", "ostr_type",
                  "Lossguide", "cbm", "average", "q")

UPSTREAM_TESTS = (
    ("CATBOOST-TEST-001", "catboost/pytest/test.py::test_per_object_feature_penalties"),
    ("CATBOOST-TEST-002", "catboost/pytest/test.py::test_unrelated"),
)

PENALTIES = "parameter:training:per_object_feature_penalties"


def run(script: Path, *args, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(script), *map(str, args)],
                          capture_output=True, text=True, check=False, env=env, timeout=120)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


class FeatureRegistryTestCase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.source = self.base / "upstream"
        self.root = self.base / "root"
        for name, text in TREE.items():
            self.add_source(name, text)
        write(self.root / TESTS, {"schema_version": 1, "source_sha": SHA, "entries": [
            {"id": test_id, "upstream_test_id": name} for test_id, name in UPSTREAM_TESTS]})
        write(self.root / EXCLUSIONS, {"schema_version": 1, "source_sha": SHA, "entries": [
            {"name": name, "binding": binding, "source": {"sha": SHA, "path": path},
             "reason": "Binding-only argument.", "status": "proposed", "approval": None}
            for binding, name, path in EXCLUDED]})
        self.registry_path = self.root / REGISTRY
        generated = self.generate()
        self.assertEqual(generated.returncode, 0, generated.stderr)

    def add_source(self, name: str, text: str) -> None:
        target = self.source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def append_source(self, name: str, text: str) -> None:
        with (self.source / name).open("a", encoding="utf-8") as stream:
            stream.write(text)

    def generate(self, out: Path | None = None, source: Path | None = None,
                 env: dict | None = None) -> subprocess.CompletedProcess:
        arguments = ["--out", out or self.registry_path, "--tests", self.root / TESTS]
        if env is None:
            arguments += ["--source", source or self.source]
        return run(INVENTORY, *arguments, env=env)

    def check(self, script: Path = CHECK) -> subprocess.CompletedProcess:
        return run(script, "--root", self.root, "--source", self.source)

    def registry(self) -> dict:
        return read(self.registry_path)

    def save(self, registry: dict) -> None:
        write(self.registry_path, registry)

    def entry(self, registry: dict, key: str) -> dict:
        return next(e for e in registry["entries"] if e["key"] == key)

    def change(self, key: str, **fields) -> None:
        registry = self.registry()
        self.entry(registry, key).update(fields)
        self.save(registry)

    def exclusions(self) -> dict:
        return read(self.root / EXCLUSIONS)

    def change_exclusion(self, name: str, **fields) -> None:
        exclusions = self.exclusions()
        next(e for e in exclusions["entries"] if e["name"] == name).update(fields)
        write(self.root / EXCLUSIONS, exclusions)

    def assert_ok(self, result: subprocess.CompletedProcess) -> None:
        self.assertEqual((result.returncode, result.stdout.strip(), result.stderr),
                         (0, "check_upstream_features: ok", ""))

    def violations(self, result: subprocess.CompletedProcess) -> list:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        lines = result.stderr.strip().splitlines()
        parsed = [VIOLATION.match(line) for line in lines]
        self.assertTrue(all(parsed), lines)
        return sorted((m.groups() for m in parsed), key=str)

    def assert_error(self, result: subprocess.CompletedProcess, *words: str) -> None:
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertTrue(result.stderr.startswith("error: "), result.stderr)
        for word in words:
            self.assertIn(word, result.stderr)


class InventoryTests(FeatureRegistryTestCase):

    def test_registers_exactly_the_items_of_every_list(self):
        self.assertEqual({e["key"] for e in self.registry()["entries"]}, EXPECTED_KEYS)

    def test_registry_carries_schema_version_and_source_sha(self):
        registry = self.registry()
        self.assertEqual((registry["schema_version"], registry["source_sha"]), (1, SHA))

    def test_every_entry_has_every_field_with_unported_defaults(self):
        for entry in self.registry()["entries"]:
            with self.subTest(key=entry.get("key")):
                self.assertEqual(set(entry), set(REQUIRED))
                self.assertRegex(entry["id"], ID_PATTERN)
                self.assertEqual(entry["key"],
                                 f"{entry['kind']}:{entry['scope']}:{entry['name']}")
                self.assertEqual(entry["source"]["sha"], SHA)
                self.assertTrue((self.source / entry["source"]["path"]).is_file())
                self.assertIsNone(entry["csharp_counterpart"])
                self.assertEqual(entry["tests"], [])
                self.assertEqual(entry["status"], "not-ported")
                self.assertIsNone(entry["not_feature_reason"])
                self.assertTrue(entry["platform"])
                self.assertTrue(entry["acceptance_criterion"])

    def test_ids_are_unique(self):
        ids = [e["id"] for e in self.registry()["entries"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_aliases_are_recorded_on_the_canonical_entry(self):
        found = {e["key"]: sorted(e["aliases"]) for e in self.registry()["entries"]
                 if e["aliases"]}
        self.assertEqual(found, EXPECTED_ALIASES)

    def test_upstream_test_of_the_same_name_is_an_unverified_candidate(self):
        entry = self.entry(self.registry(), PENALTIES)
        self.assertEqual(entry["upstream_tests"],
                         {"status": "candidate-unverified", "ids": ["CATBOOST-TEST-001"]})

    def test_entry_without_an_upstream_test_says_so(self):
        entry = self.entry(self.registry(), "algorithm:ERawTargetType:Boolean")
        self.assertEqual(entry["upstream_tests"], {"status": "none-found", "ids": []})

    def test_per_object_feature_penalties_refers_to_the_dump_risk(self):
        self.assertIn("UsedFeaturesPerObject", self.entry(self.registry(), PENALTIES)["notes"])

    def test_generation_is_deterministic(self):
        again = self.base / "again.json"
        self.assertEqual(self.generate(out=again).returncode, 0)
        self.assertEqual(self.registry_path.read_bytes(), again.read_bytes())

    def test_regeneration_keeps_manual_fields(self):
        manual = {
            "csharp_counterpart": "CatBoost.Model.ModelFormat.Json", "status": "ported",
            "tests": ["MODEL-JSON-001"], "platform": "linux-x64",
            "acceptance_criterion": "Manual criterion.", "notes": "Manual note.",
            "upstream_tests": {"status": "verified", "ids": ["CATBOOST-TEST-002"]},
        }
        self.change("format:model:Json", **manual)
        self.change("feature:docs:loss-functions", status="not-a-feature",
                    not_feature_reason="An overview page.")
        before = self.registry()
        self.assertEqual(self.generate().returncode, 0)
        self.assertEqual(self.registry(), before)

    def test_new_upstream_item_does_not_renumber_existing_ids(self):
        before = {e["key"]: e["id"] for e in self.registry()["entries"]}
        self.add_source(CONCEPTS + "aaa-first.md", "# New\n")
        self.add_source(ENUMS, "enum class EAaa {\n    First\n};\n" + TREE[ENUMS])
        self.assertEqual(self.generate().returncode, 0)
        after = {e["key"]: e["id"] for e in self.registry()["entries"]}
        self.assertEqual({key: after[key] for key in before}, before)
        self.assertEqual(len(after), len(before) + 2)
        self.assertEqual(len(set(after.values())), len(after))

    def test_missing_source_is_an_error(self):
        result = self.generate(out=self.base / "x.json", source=self.source / "absent")
        self.assert_error(result, "source")

    def test_no_image_is_an_error(self):
        empty = self.base / "no-tools"
        empty.mkdir()
        result = self.generate(out=self.base / "x.json", env=dict(os.environ, PATH=str(empty)))
        self.assert_error(result, "source")

    def test_empty_list_is_an_error(self):
        (self.source / ENUMS).unlink()
        self.assert_error(self.generate(out=self.base / "x.json"), "algorithm")


class CompletenessTests(FeatureRegistryTestCase):

    def test_complete_registry_passes(self):
        self.assert_ok(self.check())

    def test_check_does_not_need_the_generator(self):
        alone = self.base / "alone" / "tests" / "Gates"
        alone.mkdir(parents=True)
        shutil.copy(CHECK, alone / CHECK.name)
        self.assert_ok(self.check(alone / CHECK.name))

    def test_check_writes_nothing_into_the_root(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assert_ok(self.check())
        after = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_removed_entry_of_every_kind_is_named(self):
        pristine = self.registry_path.read_bytes()
        for key in VICTIMS:
            with self.subTest(key=key):
                self.registry_path.write_bytes(pristine)
                registry = self.registry()
                registry["entries"].remove(self.entry(registry, key))
                self.save(registry)
                self.assertEqual(self.violations(self.check()), [("missing-entry", key, None)])

    def test_every_removed_entry_is_reported_in_one_run(self):
        registry = self.registry()
        for key in VICTIMS:
            registry["entries"].remove(self.entry(registry, key))
        self.save(registry)
        self.assertEqual(self.violations(self.check()),
                         sorted([("missing-entry", key, None) for key in VICTIMS], key=str))

    def test_new_item_in_the_source_is_missing(self):
        self.append_source(C_API, "CATBOOST_API size_t GetTreeCount(ModelCalcerHandle* h);\n")
        self.add_source("catboost/CMakeLists.darwin-arm64.txt", "\n")
        self.assertEqual(self.violations(self.check()), [
            ("missing-entry", "operation:c-api-model:GetTreeCount", None),
            ("missing-entry", "platform:cmake:darwin-arm64", None)])

    def test_entry_absent_from_the_source_is_stale(self):
        registry = self.registry()
        clone = dict(self.entry(registry, "format:column:Num"))
        clone.update(id="FORMAT-GHOST-001", name="Ghost", key="format:column:Ghost")
        registry["entries"].append(clone)
        self.save(registry)
        self.assertEqual(self.violations(self.check()),
                         [("stale-entry", "format:column:Ghost", None)])

    def test_removed_field_is_named_with_the_entry(self):
        victim = "format:column:Categ"
        pristine = self.registry_path.read_bytes()
        for field in REQUIRED:
            if field in ("key", "kind", "scope", "name"):
                continue
            with self.subTest(field=field):
                self.registry_path.write_bytes(pristine)
                registry = self.registry()
                del self.entry(registry, victim)[field]
                self.save(registry)
                self.assertEqual(self.violations(self.check()),
                                 [("missing-field", victim, field)])

    def test_entry_without_an_identity_field_is_not_a_pass(self):
        pristine = self.registry_path.read_bytes()
        for field in ("key", "kind", "scope", "name"):
            with self.subTest(field=field):
                self.registry_path.write_bytes(pristine)
                registry = self.registry()
                del self.entry(registry, "format:column:Categ")[field]
                self.save(registry)
                self.assertEqual(self.check().returncode, 1)

    def test_every_removed_alias_is_named(self):
        pristine = self.registry_path.read_bytes()
        for key, aliases in EXPECTED_ALIASES.items():
            for alias in aliases:
                with self.subTest(key=key, alias=alias):
                    self.registry_path.write_bytes(pristine)
                    self.change(key, aliases=[a for a in aliases if a != alias])
                    self.assertEqual(self.violations(self.check()),
                                     [("missing-alias", key, alias)])

    def test_duplicate_id_is_reported(self):
        registry = self.registry()
        registry["entries"][1]["id"] = registry["entries"][0]["id"]
        self.save(registry)
        self.assertEqual([v[0] for v in self.violations(self.check())], ["duplicate-id"])

    def test_malformed_values_are_reported(self):
        victim = "format:column:Num"
        pristine = self.registry_path.read_bytes()
        cases = (
            ("bad-id", {"id": "num"}),
            ("bad-key", {"scope": "model"}),
            ("bad-source", {"source": {"sha": "0" * 40, "path": COLUMN}}),
            ("bad-source", {"source": {"sha": SHA, "path": "catboost/absent.h"}}),
            ("bad-status", {"status": "done-ish"}),
            ("bad-status", {"status": "ported"}),
        )
        for code, fields in cases:
            with self.subTest(code=code, fields=fields):
                self.registry_path.write_bytes(pristine)
                self.change(victim, **fields)
                self.assertEqual(self.violations(self.check()), [(code, victim, None)])

    def test_per_object_feature_penalties_without_the_risk_fails(self):
        self.change(PENALTIES, notes=None)
        self.assertEqual(self.violations(self.check()),
                         [("missing-risk-note", PENALTIES, None)])


class ValueTests(FeatureRegistryTestCase):
    VICTIM = "format:column:Num"

    def test_empty_or_wrongly_typed_value_is_named(self):
        pristine = self.registry_path.read_bytes()
        cases = (
            ("platform", (None, "", "  ", 1)),
            ("acceptance_criterion", (None, "", "  ", ["criterion"])),
            ("tests", (None, "MODEL-JSON-001", {}, [1], [" "])),
            ("csharp_counterpart", ("", "  ", 1, [])),
            ("notes", (1, [], {})),
            ("not_feature_reason", (1, [], {})),
            ("aliases", (None, "alias", {}, [1], [" "])),
        )
        for field, values in cases:
            for value in values:
                with self.subTest(field=field, value=value):
                    self.registry_path.write_bytes(pristine)
                    self.change(self.VICTIM, **{field: value})
                    self.assertEqual(self.violations(self.check()),
                                     [("bad-value", self.VICTIM, field)])

    def test_filled_optional_values_pass(self):
        self.change(self.VICTIM, csharp_counterpart="CatBoost.Data.Column", notes="A note.",
                    tests=["DATA-COLUMN-001"], aliases=["Number"])
        self.assert_ok(self.check())


class NotAFeatureTests(FeatureRegistryTestCase):

    def test_feature_and_operation_with_a_reason_pass(self):
        for key in ("feature:docs:loss-functions", "operation:cli:metadata"):
            self.change(key, status="not-a-feature", not_feature_reason="Only a group.")
        self.assert_ok(self.check())

    def test_without_a_reason_fails(self):
        for reason in (None, "  "):
            with self.subTest(reason=reason):
                self.change("feature:docs:loss-functions", status="not-a-feature",
                            not_feature_reason=reason)
                self.assertEqual(self.violations(self.check()),
                                 [("reason-missing", "feature:docs:loss-functions", None)])

    def test_other_kinds_cannot_be_marked(self):
        self.change("format:column:Num", status="not-a-feature", not_feature_reason="No.")
        self.assertEqual(self.violations(self.check()),
                         [("bad-status", "format:column:Num", None)])


class UpstreamTestLinkTests(FeatureRegistryTestCase):
    VICTIM = "format:column:Num"

    def test_verified_link_to_a_registered_test_passes(self):
        self.change(self.VICTIM,
                    upstream_tests={"status": "verified", "ids": ["CATBOOST-TEST-002"]})
        self.assert_ok(self.check())

    def test_unknown_test_id_is_named(self):
        self.change(self.VICTIM, upstream_tests={"status": "candidate-unverified",
                                                 "ids": ["CATBOOST-TEST-999"]})
        self.assertEqual(self.violations(self.check()),
                         [("unknown-test", self.VICTIM, "CATBOOST-TEST-999")])

    def test_inconsistent_link_fails(self):
        for value in ({"status": "none-found", "ids": ["CATBOOST-TEST-002"]},
                      {"status": "candidate-unverified", "ids": []},
                      {"status": "verified", "ids": []},
                      {"status": "maybe", "ids": []},
                      None):
            with self.subTest(value=value):
                self.change(self.VICTIM, upstream_tests=value)
                self.assertEqual(self.violations(self.check()),
                                 [("bad-tests", self.VICTIM, None)])


class ExclusionTests(FeatureRegistryTestCase):
    KEY = "exclusion:r:r_only_option"

    def test_every_binding_only_parameter_without_an_exclusion_is_named(self):
        write(self.root / EXCLUSIONS, {"schema_version": 1, "source_sha": SHA, "entries": []})
        self.assertEqual(self.violations(self.check()), sorted(
            [("missing-exclusion", f"exclusion:{binding}:{name}", None)
             for binding, name, _ in EXCLUDED], key=str))

    def test_new_binding_parameter_is_named(self):
        self.append_source(SPARK, "  final val sparkOnly: IntParam = new IntParam(\n")
        self.assertEqual(self.violations(self.check()),
                         [("missing-exclusion", "exclusion:spark:sparkOnly", None)])

    def test_exclusion_without_a_reason_fails(self):
        for reason in (None, " "):
            with self.subTest(reason=reason):
                self.change_exclusion("r_only_option", reason=reason)
                self.assertEqual(self.violations(self.check()),
                                 [("reason-missing", self.KEY, None)])

    def test_removed_exclusion_field_is_named(self):
        pristine = self.exclusions()
        for field in EXCLUSION_REQUIRED:
            if field in ("name", "binding"):
                continue
            with self.subTest(field=field):
                exclusions = json.loads(json.dumps(pristine))
                del next(e for e in exclusions["entries"] if e["name"] == "r_only_option")[field]
                write(self.root / EXCLUSIONS, exclusions)
                self.assertEqual(self.violations(self.check()),
                                 [("missing-field", self.KEY, field)])

    def test_approved_without_a_name_and_a_date_fails(self):
        for approval in (None, {"by": "product owner"}, {"date": "2026-12-02"},
                         {"by": " ", "date": "2026-12-02"},
                         {"by": "product owner", "date": "yesterday"}):
            with self.subTest(approval=approval):
                self.change_exclusion("r_only_option", status="approved", approval=approval)
                self.assertEqual(self.violations(self.check()),
                                 [("exclusion-not-approved", self.KEY, None)])

    def test_approved_with_a_name_and_a_date_passes(self):
        self.change_exclusion("r_only_option", status="approved",
                              approval={"by": "product owner", "date": "2026-12-02"})
        self.assert_ok(self.check())

    def test_unknown_status_fails(self):
        self.change_exclusion("r_only_option", status="rejected")
        self.assertEqual(self.violations(self.check()), [("bad-status", self.KEY, None)])

    def test_exclusion_absent_from_the_binding_is_stale(self):
        exclusions = self.exclusions()
        exclusions["entries"].append(dict(exclusions["entries"][0], name="ghost"))
        write(self.root / EXCLUSIONS, exclusions)
        self.assertEqual(self.violations(self.check()),
                         [("stale-exclusion", "exclusion:r:ghost", None)])

    def test_exclusion_of_a_core_parameter_is_stale(self):
        exclusions = self.exclusions()
        exclusions["entries"].append(dict(
            exclusions["entries"][0], binding="spark", name="learningRate",
            source={"sha": SHA, "path": SPARK}))
        write(self.root / EXCLUSIONS, exclusions)
        self.assertEqual(self.violations(self.check()),
                         [("stale-exclusion", "exclusion:spark:learningRate", None)])


class BindingRuleTests(FeatureRegistryTestCase):

    def test_exclusion_of_a_name_the_core_cli_or_python_has_is_a_violation(self):
        pristine = self.exclusions()
        for name in NOT_EXCLUDABLE:
            with self.subTest(name=name):
                exclusions = json.loads(json.dumps(pristine))
                exclusions["entries"].append(
                    dict(exclusions["entries"][0], binding="r", name=name,
                         source={"sha": SHA, "path": R_FILE}))
                write(self.root / EXCLUSIONS, exclusions)
                self.assertEqual(self.violations(self.check()),
                                 [("stale-exclusion", f"exclusion:r:{name}", None)])

    def test_new_r_function_argument_without_documentation_is_named(self):
        self.append_source(R_FILE, "catboost.new <- function(undocumented_argument) {\n}\n")
        self.assertEqual(self.violations(self.check()),
                         [("missing-exclusion", "exclusion:r:undocumented_argument", None)])


class SourceRuleTests(FeatureRegistryTestCase):
    """A new construct in the sources is reported: the rules enumerate, they do not list names."""

    def test_new_upstream_constructs_are_missing(self):
        def appended(file, text):
            return file, TREE[file] + text

        def edited(file, old, new):
            self.assertEqual(TREE[file].count(old), 1, old)
            return file, TREE[file].replace(old, new)

        cases = (
            (appended(LOSS, 'int F() { return GetParamOrDefault(config, "new_loss", 1); }\n'),
             "parameter:metric:loss.new_loss"),
            (appended(LOADERS, 'TDatasetLoaderFactory::TRegistrator<TNew> A("new-scheme");\n'),
             "format:dataset:new-scheme"),
            (appended(LOADERS, 'TPairsDataLoaderFactory::TRegistrator<TNew> B("new-pairs");\n'),
             "format:pairs:new-pairs"),
            (edited(PYX, "    def _check", "    def new_method(self):\n        pass\n\n"
                                          "    def _check"),
             "feature:python:catboost.FeaturesData.new_method"),
            (appended(CORE, "\nis_new = _catboost.is_new\n"), "feature:python:catboost.core.is_new"),
            (edited(UTILS, "def create_cd(label=None):",
                    "def create_cd(label=None, new_argument=None):"),
             "parameter:python:new_argument"),
        )
        for (file, text), key in cases:
            with self.subTest(key=key):
                self.add_source(file, text)
                self.assertEqual(self.violations(self.check()), [("missing-entry", key, None)])
                self.add_source(file, TREE[file])

    def test_new_synonym_resolved_in_code_is_a_missing_alias(self):
        old = "def create_cd(label=None):\n    pass\n"
        self.assertEqual(TREE[UTILS].count(old), 1)
        self.add_source(UTILS, TREE[UTILS].replace(
            old, "def create_cd(label=None, target=None):\n"
                 "    if target is not None:\n        label = target\n"))
        self.assertEqual(self.violations(self.check()),
                         [("missing-alias", "parameter:python:label", "target")])


class UnusableInputTests(FeatureRegistryTestCase):

    LISTS = (
        ("feature:docs", (CONCEPTS + "loss-functions.md", CONCEPTS + "python-reference_pool.md",
                          INPUT_DOC, OUTPUT_DOC)),
        ("feature:export", (INIT, PYX, CORE)),
        ("feature:metric-class", (METRIC,)),
        ("parameter:method", (CORE, UTILS, PYX)),
        ("parameter:loss", (LOSS, YETIRANK)),
        ("format:dataset", (LOADERS,)),
        ("format:pairs", (LOADERS,)),
        ("format:baseline", (LOADERS,)),
        ("format:file", (INPUT_DOC, OUTPUT_DOC)),
        ("feature:python", (CORE, PYTHON + "utils.py", PYTHON + "eval/catboost_evaluation.py")),
        ("parameter:training", (PLAIN, TEXT, EMBEDDING)),
        ("parameter:cli", (BIND, ROC)),
        ("parameter:metric", (METRIC, CACHING)),
        ("parameter:python", (CORE,)),
        ("format:model", (MODEL_ENUMS,)),
        ("format:column", (COLUMN,)),
        ("algorithm", (ENUMS,)),
        ("platform:cmake", ("catboost/CMakeLists.linux-x86_64.txt",
                            "catboost/libs/model/CMakeLists.linux-x86_64.txt",
                            "catboost/libs/model/CMakeLists.windows-x86_64-cuda.txt")),
        ("operation:c-api-model", (C_API,)),
        ("operation:c-api-train", (TRAIN_API,)),
        ("operation:cpp-api", (WRAPPER,)),
        ("operation:cli", (MAIN, METADATA)),
        ("exclusion:r", (R_FILE,)),
        ("exclusion:spark", (SPARK,)),
        ("exclusion:jvm", (JVM,)),
    )

    def test_empty_list_is_not_a_pass(self):
        for name, files in self.LISTS:
            with self.subTest(list=name):
                for file in files:
                    (self.source / file).write_text("\n", encoding="utf-8")
                    if file.endswith((".md", ".txt")):
                        (self.source / file).unlink()
                self.assert_error(self.check(), name)
                for file in files:
                    self.add_source(file, TREE[file])

    def test_missing_source_is_an_error(self):
        result = run(CHECK, "--root", self.root, "--source", self.source / "absent")
        self.assert_error(result, "source")

    def test_no_image_is_an_error(self):
        empty = self.base / "no-tools"
        empty.mkdir()
        result = run(CHECK, "--root", self.root, env=dict(os.environ, PATH=str(empty)))
        self.assert_error(result, "source")

    def test_missing_file_is_an_error(self):
        for relative in (REGISTRY, EXCLUSIONS, TESTS):
            with self.subTest(file=relative):
                path = self.root / relative
                content = path.read_bytes()
                path.unlink()
                self.assert_error(self.check(), Path(relative).name)
                path.write_bytes(content)

    def test_unreadable_file_is_an_error(self):
        for relative in (REGISTRY, EXCLUSIONS, TESTS):
            with self.subTest(file=relative):
                path = self.root / relative
                content = path.read_bytes()
                path.write_text('{"schema_version": 1, "entries": [', encoding="utf-8")
                self.assert_error(self.check(), Path(relative).name)
                path.write_bytes(content)

    def test_empty_registry_is_an_error(self):
        registry = self.registry()
        registry["entries"] = []
        self.save(registry)
        self.assert_error(self.check(), "upstream-features.json")

    def test_registry_of_another_sha_is_an_error(self):
        registry = self.registry()
        registry["source_sha"] = "0" * 40
        self.save(registry)
        self.assert_error(self.check(), "sha")


if __name__ == "__main__":
    unittest.main()
