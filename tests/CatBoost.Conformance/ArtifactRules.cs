namespace CatBoost.Conformance;

/// <summary>A step of a path into a JSON value: a key of an object or an index of an array.</summary>
internal readonly record struct Segment(string? Key, int Index)
{
    public static Segment Of(string key) => new(key, -1);

    public static Segment Of(int index) => new(null, index);
}

/// <summary>How the value at a path is compared.</summary>
/// <param name="Position">The stage, iteration and depth of the value.</param>
/// <param name="Tolerant">Whether a number here is compared with the tolerance of AD-22.</param>
internal readonly record struct Rule(Position Position, bool Tolerant = false);

/// <summary>
/// The classification of every field of the artifacts: what AD-22 compares with its tolerance and
/// which stage computes it. A field that is not listed here is compared exactly.
/// </summary>
internal static class ArtifactRules
{
    private static readonly string[] MetricValues =
        ["learn_best_error", "test_best_error", "learn_metrics_history", "test_metrics_history"];

    private static readonly string[] BestScores = ["score", "score_stdev", "drawn", "weighted_score", "gain"];

    private static readonly string[] PredictionColumns =
        ["RawFormulaVal", "Probability", "LogProbability", "Exponent", "RMSEWithUncertainty"];

    /// <summary><c>error.json</c>: the error condition, all exact.</summary>
    public static Rule Error(IReadOnlyList<Segment> path) => new(new Position(Stage.Preprocessing));

    /// <summary><c>model.json</c>.</summary>
    public static Rule Model(IReadOnlyList<Segment> path) => Key(path, 0) switch
    {
        // The borders and CTRs of the model are those of the splits that its trees use.
        "features_info" when Key(path, 1) == "float_features" && Key(path, 3) == "borders" =>
            new Rule(new Position(Stage.Quantization, AfterTrees: true)),
        "features_info" when Key(path, 1) == "ctrs" => new Rule(new Position(Stage.Ctr, AfterTrees: true)),
        "features_info" => new Rule(new Position(Stage.Quantization)),
        "ctr_data" => new Rule(new Position(Stage.Ctr, AfterTrees: true)),
        "scale_and_bias" => new Rule(new Position(Stage.LeafEstimation), Tolerant: true),
        "model_info" when Key(path, 1) == "training" => new Rule(
            new Position(Stage.Metric),
            Tolerant: Key(path, 2) == "metrics" && MetricValues.Contains(Key(path, 3), StringComparer.Ordinal)),
        "oblivious_trees" => Tree(path),
        _ => new Rule(new Position(Stage.Preprocessing)),
    };

    /// <summary>Whether a different length of the array at this path of the model is a different shape.</summary>
    public static bool IsModelShape(IReadOnlyList<Segment> path) =>
        Key(path, 0) == "oblivious_trees"
        && (path.Count == 1 || (path.Count == 3 && Key(path, 2) is "splits" or "leaf_values" or "leaf_weights"));

    /// <summary>Whether the elements of a leaf array of another length say nothing.</summary>
    public static bool IsLeafArray(IReadOnlyList<Segment> path) =>
        path.Count == 3 && Key(path, 0) == "oblivious_trees" && Key(path, 2) is "leaf_values" or "leaf_weights";

    /// <summary>The position of a different shape: the first tree that is missing, extra or unlike.</summary>
    public static Position ModelShape(IReadOnlyList<Segment> path, int expectedLength, int actualLength) =>
        new(Stage.Tree, (path.Count == 1 ? Math.Min(expectedLength, actualLength) : path[1].Index) + 1);

    /// <summary>The header record of a dump: the state before the first iteration.</summary>
    public static Rule DumpHeader(IReadOnlyList<Segment> path) => Key(path, 0) switch
    {
        "features_checksum" => new Rule(new Position(Stage.Quantization)),
        "starting_approx" or "approx" => new Rule(new Position(Stage.Preprocessing), Tolerant: true),
        _ => new Rule(new Position(Stage.Preprocessing)),
    };

    /// <summary>A split choice record of a dump.</summary>
    public static Rule DumpSplit(IReadOnlyList<Segment> path, int iteration, int depth)
    {
        var tolerant = Key(path, 0) switch
        {
            "score_stdev" or "score_before_split" => true,
            // candidates[c].best.<score>
            "candidates" when Key(path, 2) == "best" => BestScores.Contains(Key(path, 3), StringComparer.Ordinal),
            // candidates[c].features[f].bins[b][3 and 4]: the score without noise and the drawn score
            "candidates" => path.Count == 7 && Key(path, 2) == "features" && Key(path, 4) == "bins"
                && path[6].Index is 3 or 4,
            _ => false,
        };
        return new Rule(new Position(Stage.Split, iteration, depth), tolerant);
    }

    /// <summary>An iteration record of a dump: its tree, leaves and the state for the next one.</summary>
    public static Rule DumpIteration(IReadOnlyList<Segment> path, int iteration) => Key(path, 0) switch
    {
        "tree" when Key(path, 1) == "splits" => new Rule(
            new Position(Stage.Split, iteration, path.Count > 2 ? path[2].Index : null)),
        "leaf_values" => new Rule(new Position(Stage.LeafEstimation, iteration), Tolerant: true),
        "leaf_weights" => new Rule(new Position(Stage.LeafEstimation, iteration)),
        "starting_approx" or "approx" => new Rule(new Position(Stage.Tree, iteration), Tolerant: true),
        _ => new Rule(new Position(Stage.Tree, iteration)),
    };

    /// <summary>Whether a column of <c>predictions.tsv</c> holds predictions or probabilities.</summary>
    public static bool IsPredictionColumn(string column) =>
        PredictionColumns.Contains(column.Split(':')[0], StringComparer.Ordinal);

    private static Rule Tree(IReadOnlyList<Segment> path)
    {
        if (path.Count < 2)
        {
            return new Rule(new Position(Stage.Tree));
        }

        var iteration = path[1].Index + 1;
        if (Key(path, 2) == "splits" && Key(path, 4) == "split_index")
        {
            // The number in the list of the used borders, derived from all the splits.
            return new Rule(new Position(Stage.Split, AfterTrees: true));
        }

        return Key(path, 2) switch
        {
            "splits" => new Rule(new Position(Stage.Split, iteration, path.Count > 3 ? path[3].Index : null)),
            "leaf_values" => new Rule(new Position(Stage.LeafEstimation, iteration), Tolerant: true),
            "leaf_weights" => new Rule(new Position(Stage.LeafEstimation, iteration)),
            _ => new Rule(new Position(Stage.Tree, iteration)),
        };
    }

    private static string? Key(IReadOnlyList<Segment> path, int index) => index < path.Count ? path[index].Key : null;
}
