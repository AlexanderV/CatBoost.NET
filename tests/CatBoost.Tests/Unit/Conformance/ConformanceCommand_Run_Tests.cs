using System.Globalization;
using System.Text;
using System.Text.Json.Nodes;
using AwesomeAssertions;
using NUnit.Framework;

namespace CatBoost.Tests.Unit.Conformance;

/// <summary>
/// GATE-CONFORMANCE-001: the conformance command, as its contract in tests/CatBoost.Conformance/README.md
/// states it. Expected values are the literals of the golden fixtures; distortions are made in temporary
/// copies only.
/// </summary>
[TestFixture]
public sealed class ConformanceCommand_Run_Tests
{
    private const string Higgs = "higgs-rmse";
    private const string HiggsDump = "higgs-rmse-dump";
    private const string Adult = "adult-logloss";
    private const string Multiclass = "cloudness_small-multiclass";
    private const string DepthError = "adult-depth-limit-error";

    private const string Model = "model.json";
    private const string Predictions = "predictions.tsv";
    private const string LeafIndexes = "leaf_indexes.tsv";
    private const string ErrorFile = "error.json";
    private const string Dump = "dump.jsonl.gz";
    private const string Manifest = "manifest.json";

    private const string Present = "<present>";
    private const string Absent = "<absent>";
    private const string Failed = "conformance: failed";
    private const string Succeeded = "conformance: ok";
    private const string Marker = " [exception_candidate]";
    private const string FirstSplit = "split:1:0";
    private const string FirstSplitPath = "split[iteration=1,depth=0].";
    private const string Unreadable = "<unreadable>";

    private static readonly IEnumerable<double?> NoErrors = [null, null, null];

    // ----- Match ---------------------------------------------------------------------------------

    /// <summary>Every case of the repository passes on copies of its fixtures, listed by name.</summary>
    [Test]
    public void Run_RepositoryWithoutResults_PassesEveryCaseByNameAndKeepsTheFixtures()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace();
        var testData = Path.Combine(ConformanceWorkspace.RepositoryRoot, "tests", "TestData");
        var reference = Path.Combine(ConformanceWorkspace.RepositoryRoot, "reference", "cases");
        var names = Directory.EnumerateFiles(reference, "*.json")
            .Select(file => Path.GetFileNameWithoutExtension(file))
            .Order(StringComparer.Ordinal)
            .ToArray();
        names.Should().Contain([DepthError, Adult, "adult-logloss-dump", Multiclass, Higgs, HiggsDump, "querywise-queryrmse", "querywise-yetirank"]);
        var fixtures = ConformanceWorkspace.Snapshot(testData);
        var descriptions = ConformanceWorkspace.Snapshot(reference);

        // Act
        var run = ConformanceWorkspace.Run(ConformanceWorkspace.RepositoryRoot, ["--out", workspace.Out]);

        // Assert
        run.Error.Should().BeEmpty();
        run.ExitCode.Should().Be(0);
        IEnumerable<string> lines = [.. names.Select(name => name + ": passed"), Succeeded];
        run.Output.Should().Equal(lines);
        names.Select(name => (string?)workspace.ReadReport(name)["status"]).Should().OnlyContain(status => status == "passed");
        ConformanceWorkspace.Snapshot(testData).Should().Equal(fixtures);
        ConformanceWorkspace.Snapshot(reference).Should().Equal(descriptions);
    }

    /// <summary>A results directory identical to the fixtures passes; lines follow the argument order.</summary>
    [Test]
    public void Run_IdenticalResultsDirectory_PassesInTheArgumentOrder()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs, HiggsDump, DepthError);
        workspace.CreateResults(Higgs, HiggsDump, DepthError);

        // Act
        var run = workspace.Compare(HiggsDump, Higgs, DepthError);

        // Assert
        run.Error.Should().BeEmpty();
        run.ExitCode.Should().Be(0);
        run.Output.Should().Equal(HiggsDump + ": passed", Higgs + ": passed", DepthError + ": passed", Succeeded);
    }

    /// <summary>The report of a passed case holds the comparison type, reference, environment and parameters.</summary>
    [Test]
    public void Run_PassedCaseWithoutResults_WritesTheReportOfTheContract()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        var manifest = ConformanceWorkspace.ReadJson(workspace.FixtureFile(HiggsDump, Manifest));
        var description = ConformanceWorkspace.ReadJson(workspace.DescriptionPath(HiggsDump));

        // Act
        var run = workspace.RunToOut(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(0);
        var report = workspace.ReadReport(HiggsDump);
        report.Select(property => property.Key).Should().BeEquivalentTo(
            "case", "status", "comparison_type", "relative_tolerance", "atol", "reference_sha", "reference",
            "environment", "parameters", "results_source", "exception_candidate", "divergence_count",
            "first_divergence", "divergences");
        ((string?)report["case"]).Should().Be(HiggsDump);
        ((string?)report["status"]).Should().Be("passed");
        ((string?)report["comparison_type"]).Should().Be("ad22");
        ((double)report["relative_tolerance"]!).Should().Be(1e-9);
        ((double)report["atol"]!).Should().Be(0);
        ((string?)report["reference_sha"]).Should().Be("b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084");
        JsonNode.DeepEquals(report["reference"], manifest["reference"]).Should().BeTrue();
        ((string?)report["results_source"]).Should().Be("reference_copy");
        ((bool)report["exception_candidate"]!).Should().BeFalse();
        ((int)report["divergence_count"]!).Should().Be(0);
        report["first_divergence"].Should().BeNull();
        report["divergences"]!.AsArray().Should().BeEmpty();

        var environment = report["environment"]!.AsObject();
        environment.Select(property => property.Key).Should().BeEquivalentTo("reference", "conformance");
        JsonNode.DeepEquals(environment["reference"], manifest["environment"]).Should().BeTrue();
        var conformance = environment["conformance"]!.AsObject();
        conformance.Select(property => property.Key).Should().BeEquivalentTo("os", "architecture", "runtime");
        conformance.Select(property => (string?)property.Value).Should().NotContain(value => string.IsNullOrWhiteSpace(value));

        var parameters = report["parameters"]!.AsObject();
        string[] fields = ["dataset", "operation", "parameters", "seed", "backend", "threads", "expected"];
        parameters.Select(property => property.Key).Should().BeEquivalentTo(fields);
        fields.Should().OnlyContain(field => JsonNode.DeepEquals(parameters[field], description[field]));
    }

    /// <summary>The raw results are saved as they are, without the manifest.</summary>
    [Test]
    public void Run_WithoutResults_SavesTheComparedFilesAsTheyAre()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        workspace.CreateResults(HiggsDump);

        // Act
        var run = workspace.RunToOut(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(0);
        ConformanceWorkspace.Snapshot(Path.Combine(workspace.Out, HiggsDump, "results"))
            .Should().Equal(ConformanceWorkspace.Snapshot(Path.Combine(workspace.Results, HiggsDump)));
    }

    /// <summary>A failing run saves the distorted files, names their source and keeps the fixtures.</summary>
    [Test]
    public void Run_DistortedResults_SavesThemAndNamesTheSource()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, LeafIndexes), "Tree=2", 0, "0", "1");
        var fixtures = ConformanceWorkspace.Snapshot(workspace.Root);

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(Higgs);
        ((string?)report["status"]).Should().Be("failed");
        ((string?)report["results_source"]).Should().Be(Path.GetFullPath(Path.Combine(workspace.Results, Higgs)));
        ((int)report["divergence_count"]!).Should().Be(1);
        JsonNode.DeepEquals(report["first_divergence"], report["divergences"]![0]).Should().BeTrue();
        ConformanceWorkspace.Snapshot(Path.Combine(workspace.Out, Higgs, "results"))
            .Should().Equal(ConformanceWorkspace.Snapshot(Path.Combine(workspace.Results, Higgs)));
        ConformanceWorkspace.Snapshot(workspace.Root).Should().Equal(fixtures);
    }

    /// <summary>Without <c>--out</c> the reports go to artifacts/conformance of the repository root.</summary>
    [Test]
    public void Run_WithoutOut_WritesBelowArtifactsOfTheRepositoryRoot()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        var target = Path.Combine(workspace.Root, "artifacts", "conformance", Higgs);

        // Act
        var run = workspace.Run();

        // Assert
        run.ExitCode.Should().Be(0);
        File.Exists(Path.Combine(target, "report.json")).Should().BeTrue();
        File.Exists(Path.Combine(target, "results", Model)).Should().BeTrue();
    }

    /// <summary>An earlier report and earlier raw results of the case are replaced.</summary>
    [Test]
    public void Run_EarlierOutputOfTheCase_IsReplaced()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        var results = Path.Combine(workspace.Out, Higgs, "results");
        Directory.CreateDirectory(results);
        File.WriteAllText(Path.Combine(results, "stale.txt"), "stale");
        File.WriteAllText(Path.Combine(workspace.Out, Higgs, "report.json"), "stale");

        // Act
        var run = workspace.RunToOut(Higgs);

        // Assert
        run.ExitCode.Should().Be(0);
        Directory.EnumerateFiles(results).Select(file => Path.GetFileName(file))
            .Should().BeEquivalentTo(Model, Predictions, LeafIndexes);
        ((string?)workspace.ReadReport(Higgs)["status"]).Should().Be("passed");
    }

    /// <summary>Relative <c>--results</c> and <c>--out</c> are resolved from the current directory.</summary>
    [Test]
    public void Run_RelativeResultsAndOut_AreResolvedFromTheCurrentDirectory()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var current = Directory.GetCurrentDirectory();

        // Act
        var run = workspace.Run("--results", Path.GetRelativePath(current, workspace.Results), "--out", Path.GetRelativePath(current, workspace.Out), Higgs);

        // Assert
        run.ExitCode.Should().Be(0);
        ((string?)workspace.ReadReport(Higgs)["results_source"]).Should().Be(Path.GetFullPath(Path.Combine(workspace.Results, Higgs)));
    }

    /// <summary>Key order and the notation of an exact number do not matter.</summary>
    [Test]
    public void Run_SameJsonValuesInOtherOrderAndNotation_Passes()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(DepthError, Higgs);
        workspace.CreateResults(DepthError, Higgs);
        var message = ConformanceWorkspace.ReadJson(workspace.ResultFile(DepthError, ErrorFile))["message"]!.ToJsonString();
        File.WriteAllText(workspace.ResultFile(DepthError, ErrorFile), $"{{\"message\":{message},\"exit_code\":1.0,\"step\":\"fit\"}}");
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"leaf_weights\"", "17", "17.0");
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"training\"", "{\\\"metrics\\\":", "{ \\\"metrics\\\" : ");

        // Act
        var run = workspace.Compare(DepthError, Higgs);

        // Assert
        run.Error.Should().BeEmpty();
        run.ExitCode.Should().Be(0);
    }

    // ----- Exact quantities ----------------------------------------------------------------------

    /// <summary>A split border is exact, even for a change far inside the tolerance; the line is complete.</summary>
    [Test]
    public void Run_OtherSplitBorder_FailsAtSplitWithTheCompleteLine()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"splits\"", "0.7948460578918457", "0.794846058");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        run.Error.Should().Equal(
            "higgs-rmse: failed at split, iteration 1: model.json oblivious_trees[0].splits[1].border: expected 0.7948460578918457, actual 0.794846058",
            Failed);
        var report = workspace.ReadReport(Higgs);
        First(report).Should().Be(new Divergence("split", 1, Model, "oblivious_trees[0].splits[1].border", "0.7948460578918457", "0.794846058"));
        Errors(report["first_divergence"]!).Should().Equal(NoErrors);
        ((bool)report["exception_candidate"]!).Should().BeFalse("a case without a dump is never marked");
    }

    /// <summary>The split feature is exact.</summary>
    [Test]
    public void Run_OtherSplitFeature_FailsAtSplit()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"splits\"", "\"float_feature_index\": 7,", "\"float_feature_index\": 8,");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        First(workspace.ReadReport(Higgs))
            .Should().Be(new Divergence("split", 1, Model, "oblivious_trees[0].splits[0].float_feature_index", "7", "8"));
    }

    /// <summary>The leaf of every object is exact.</summary>
    [Test]
    public void Run_OtherLeafOfAnObject_FailsAtTreeWithTheCompleteLine()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, LeafIndexes), "Tree=2", 0, "0", "1");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        run.Error.Should().Equal("higgs-rmse: failed at tree, iteration 3: leaf_indexes.tsv Tree=2[0]: expected 0, actual 1", Failed);
        First(workspace.ReadReport(Higgs)).Should().Be(new Divergence("tree", 3, LeafIndexes, "Tree=2[0]", "0", "1"));
    }

    /// <summary>The number of trees is exact; the iteration is that of the first missing or extra tree.</summary>
    [TestCase(false, 20, "19")]
    [TestCase(true, 21, "21")]
    public void Run_OtherNumberOfTrees_FailsAtTree(bool addTree, int iteration, string actual)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.EditJson(workspace.ResultFile(Higgs, Model), model =>
        {
            var trees = model["oblivious_trees"]!.AsArray();
            if (addTree)
            {
                trees.Add(trees[19]!.DeepClone());
            }
            else
            {
                trees.RemoveAt(19);
            }
        });

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        First(workspace.ReadReport(Higgs)).Should().Be(new Divergence("tree", iteration, Model, "oblivious_trees (length)", "20", actual));
    }

    /// <summary>A tree of another shape is one divergence: its leaf arrays of another length are not compared.</summary>
    [Test]
    public void Run_LeafArrayOfOtherLength_FailsAtTreeOnly()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.EditJson(workspace.ResultFile(Higgs, Model),
            model => model["oblivious_trees"]![4]!["leaf_values"]!.AsArray().RemoveAt(0));

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Higgs))
            .Should().Equal(new Divergence("tree", 5, Model, "oblivious_trees[4].leaf_values (length)", "64", "63"));
    }

    /// <summary>The error condition is exact: step, exit code, message and JSON type.</summary>
    [TestCase("\"exit_code\": 1", "\"exit_code\": 2", "exit_code", "1", "2")]
    [TestCase("\"exit_code\": 1", "\"exit_code\": \"1\"", "exit_code", "1", "\"1\"")]
    [TestCase("\"step\": \"fit\"", "\"step\": \"calc\"", "step", "\"fit\"", "\"calc\"")]
    public void Run_OtherErrorCondition_FailsAtPreprocessing(string oldText, string newText, string path, string expected, string actual)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(DepthError);
        workspace.CreateResults(DepthError);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(DepthError, ErrorFile), "{", oldText, newText);

        // Act
        var run = workspace.Compare(DepthError);

        // Assert
        run.ExitCode.Should().Be(1);
        run.Error.Should().Equal($"{DepthError}: failed at preprocessing: error.json {path}: expected {expected}, actual {actual}", Failed);
        First(workspace.ReadReport(DepthError)).Should().Be(new Divergence("preprocessing", null, ErrorFile, path, expected, actual));
    }

    /// <summary>Exact quantities of model.json and TSV, including changes far inside the tolerance.</summary>
    [TestCaseSource(nameof(ExactModelDistortions))]
    public void Run_ChangedExactQuantityOfTheModel_FailsAtItsStage(Distortion distortion)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(distortion.CaseName);
        workspace.CreateResults(distortion.CaseName);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(distortion.CaseName, Model), distortion.Anchor, distortion.Expected, distortion.Actual);

        // Act
        var run = workspace.Compare(distortion.CaseName);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(distortion.CaseName)).Should().Equal(
            new Divergence(distortion.Place.Stage, distortion.Place.Iteration, Model, distortion.Place.Path, distortion.Expected, distortion.Actual));
    }

    /// <summary>A counter of the CTR tables is exact and belongs to the CTR stage.</summary>
    [Test]
    public void Run_OtherCtrData_FailsAtCtr()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Adult);
        workspace.CreateResults(Adult);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Adult, Model), "\"ctr_data\"", "\"counter_denominator\": 93", "\"counter_denominator\": 94");

        // Act
        var run = workspace.Compare(Adult);

        // Assert
        run.ExitCode.Should().Be(1);
        var first = First(workspace.ReadReport(Adult));
        first.Should().Be(new Divergence("ctr", null, Model, first.Path, "93", "94"));
        first.Path.Should().StartWith("ctr_data").And.EndWith(".counter_denominator");
    }

    /// <summary>Exact columns of predictions.tsv are not compared with tolerance.</summary>
    [TestCase("Class", "1", "1.0000000001")]
    [TestCase("SampleId", "0", "7")]
    public void Run_ChangedExactPredictionColumn_FailsAtPrediction(string column, string expected, string actual)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Adult);
        workspace.CreateResults(Adult);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Adult, Predictions), column, 0, expected, actual);

        // Act
        var run = workspace.Compare(Adult);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Adult))
            .Should().Equal(new Divergence("prediction", null, Predictions, column + "[0]", expected, actual));
    }

    /// <summary>
    /// Exact quantities of the dump: RNG state (64-bit integers without loss), checksums, splits of the
    /// tree and leaf weights.
    /// </summary>
    [TestCaseSource(nameof(ExactDumpDistortions))]
    public void Run_ChangedExactQuantityOfTheDump_FailsAtItsStage(DumpDistortion distortion)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        workspace.CreateResults(HiggsDump);
        ConformanceWorkspace.EditDump(workspace.ResultFile(HiggsDump, Dump), distortion.Record, distortion.Anchor, distortion.Expected, distortion.Actual);

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(HiggsDump)).Should().Equal(
            new Divergence(distortion.Place.Stage, distortion.Place.Iteration, Dump, distortion.Place.Path, distortion.Expected, distortion.Actual));
    }

    // ----- Tolerance -----------------------------------------------------------------------------

    /// <summary>Quantities that AD-22 names pass inside the relative tolerance of 1e-9.</summary>
    [TestCaseSource(nameof(TolerantDistortions))]
    public void Run_TolerantQuantityInsideTheTolerance_Passes(TolerantDistortion distortion)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(distortion.Target.CaseName);
        workspace.CreateResults(distortion.Target.CaseName);
        Apply(workspace, distortion, distortion.Inside);

        // Act
        var run = workspace.Compare(distortion.Target.CaseName);

        // Assert
        run.Error.Should().BeEmpty();
        run.ExitCode.Should().Be(0);
    }

    /// <summary>The same quantities fail beyond it, with stage, iteration, index and the three errors.</summary>
    [TestCaseSource(nameof(TolerantDistortions))]
    public void Run_TolerantQuantityOutsideTheTolerance_FailsWithIndexAndErrors(TolerantDistortion distortion)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(distortion.Target.CaseName);
        workspace.CreateResults(distortion.Target.CaseName);
        Apply(workspace, distortion, distortion.Outside);

        // Act
        var run = workspace.Compare(distortion.Target.CaseName);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(distortion.Target.CaseName);
        Divergences(report).Should().Equal(new Divergence(
            distortion.Place.Stage, distortion.Place.Iteration, distortion.Target.File, distortion.Place.Path, distortion.Expected, distortion.Outside));
        Errors(report["first_divergence"]!).Should().NotContainNulls();
        var iteration = distortion.Place.Iteration is { } number ? $", iteration {number}" : string.Empty;
        run.Error.Should().HaveCount(2);
        run.Error[0].Should()
            .StartWith($"{distortion.Target.CaseName}: failed at {distortion.Place.Stage}{iteration}: {distortion.Target.File} {distortion.Place.Path}: expected {distortion.Expected}, actual {distortion.Outside}, absolute error ")
            .And.Contain(", relative error ").And.Contain(", ulp error ").And.NotContain(Marker);
    }

    /// <summary>Half of the scale of 1: every error is exact in binary floating point.</summary>
    [Test]
    public void Run_ScaleHalved_ReportsExactAbsoluteRelativeAndUlpErrors()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"scale_and_bias\"", "1", "0.5");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(Higgs);
        First(report).Should().Be(new Divergence("leaf_estimation", null, Model, "scale_and_bias[0]", "1", "0.5"));
        Errors(report["first_divergence"]!).Should().Equal(0.5, 0.5, 4503599627370496.0);
        run.Error[0].Should().StartWith(
            "higgs-rmse: failed at leaf_estimation: model.json scale_and_bias[0]: expected 1, actual 0.5, absolute error 0.5, relative error 0.5, ulp error ");
    }

    /// <summary>
    /// A leaf value moved by 2^20 representable doubles stays inside the tolerance; by 2^24 it is outside,
    /// and the errors count those steps. The unit in the last place of this value is 2^-56.
    /// </summary>
    [Test]
    public void Run_LeafValueMovedByRepresentableSteps_PassesOrReportsTheSteps()
    {
        // Arrange
        const double Leaf = -0.10668316781520844;
        var near = BitConverter.Int64BitsToDouble(BitConverter.DoubleToInt64Bits(Leaf) + (1L << 20));
        var far = BitConverter.Int64BitsToDouble(BitConverter.DoubleToInt64Bits(Leaf) + (1L << 24));
        using var inside = new ConformanceWorkspace(Higgs);
        using var outside = new ConformanceWorkspace(Higgs);
        inside.CreateResults(Higgs);
        outside.CreateResults(Higgs);
        ConformanceWorkspace.ReplaceAfter(inside.ResultFile(Higgs, Model), "\"leaf_values\"", Text(Leaf), Text(near));
        ConformanceWorkspace.ReplaceAfter(outside.ResultFile(Higgs, Model), "\"leaf_values\"", Text(Leaf), Text(far));

        // Act
        var passed = inside.Compare(Higgs);
        var failed = outside.Compare(Higgs);

        // Assert
        passed.ExitCode.Should().Be(0);
        failed.ExitCode.Should().Be(1);
        var report = outside.ReadReport(Higgs);
        First(report).Should().Be(new Divergence("leaf_estimation", 1, Model, "oblivious_trees[0].leaf_values[0]", Text(Leaf), Text(far)));
        var absolute = Math.ScaleB(1.0, -32);
        Errors(report["first_divergence"]!).Should().Equal(absolute, absolute / Math.Abs(far), 16777216.0);
    }

    // ----- Special values ------------------------------------------------------------------------

    /// <summary>NaN and the infinities of model.json match only their own kind.</summary>
    [TestCase("NaN", "NaN", true)]
    [TestCase("Infinity", "Infinity", true)]
    [TestCase("-Infinity", "-Infinity", true)]
    [TestCase("NaN", "Infinity", false)]
    [TestCase("NaN", "0", false)]
    [TestCase("Infinity", "-Infinity", false)]
    [TestCase("Infinity", "1e308", false)]
    [TestCase("-Infinity", "NaN", false)]
    [TestCase("-0.10668316781520844", "NaN", false)]
    [TestCase("-0.10668316781520844", "Infinity", false)]
    [TestCase("-0.10668316781520844", "-Infinity", false)]
    public void Run_SpecialLeafValue_MatchesByKind(string expected, string actual, bool same)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.FixtureFile(Higgs, Model), "\"leaf_values\"", "-0.10668316781520844", expected);
        workspace.Rehash(Higgs, Model);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"leaf_values\"", expected, actual);
        // A second value inside the tolerance keeps the files from being equal byte for byte.
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"leaf_values\"", "0.09900990128517151", "0.0990099012851716");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(same ? 0 : 1);
        Divergence[] divergences = same
            ? []
            : [new("leaf_estimation", 1, Model, "oblivious_trees[0].leaf_values[0]", expected, actual)];
        var report = workspace.ReadReport(Higgs);
        Divergences(report).Should().Equal(divergences);
        report["divergences"]!.AsArray().SelectMany(node => Errors(node!))
            .Should().Equal(Enumerable.Repeat<double?>(null, 3 * divergences.Length));
    }

    /// <summary>The spellings <c>nan</c>, <c>inf</c> and <c>-inf</c> of TSV match only their own kind.</summary>
    [TestCase("nan", "nan", true)]
    [TestCase("inf", "inf", true)]
    [TestCase("-inf", "-inf", true)]
    [TestCase("nan", "inf", false)]
    [TestCase("inf", "-inf", false)]
    [TestCase("-inf", "nan", false)]
    [TestCase("nan", "0.7647509296", false)]
    [TestCase("0.7647509296", "inf", false)]
    public void Run_SpecialPrediction_MatchesByKind(string expected, string actual, bool same)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.SetCell(workspace.FixtureFile(Higgs, Predictions), "RawFormulaVal", 0, "0.7647509296", expected);
        workspace.Rehash(Higgs, Predictions);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, Predictions), "RawFormulaVal", 0, expected, actual);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, Predictions), "RawFormulaVal", 3, "0.5444328898", "0.5444328899");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(same ? 0 : 1);
        Divergence[] divergences = same ? [] : [new("prediction", null, Predictions, "RawFormulaVal[0]", expected, actual)];
        Divergences(workspace.ReadReport(Higgs)).Should().Equal(divergences);
    }

    /// <summary>The strings "NaN", "Infinity" and "-Infinity" of the dump match only their own kind.</summary>
    [TestCase("\"NaN\"", "\"NaN\"", true)]
    [TestCase("\"Infinity\"", "\"Infinity\"", true)]
    [TestCase("\"-Infinity\"", "\"-Infinity\"", true)]
    [TestCase("\"NaN\"", "\"Infinity\"", false)]
    [TestCase("\"Infinity\"", "\"-Infinity\"", false)]
    [TestCase("\"-Infinity\"", "0.603960394859314", false)]
    public void Run_SpecialDumpValue_MatchesByKind(string expected, string actual, bool same)
    {
        // Arrange
        const string Anchor = "\"starting_approx\":[";
        using var workspace = new ConformanceWorkspace(HiggsDump);
        ConformanceWorkspace.EditDump(workspace.FixtureFile(HiggsDump, Dump), "header", Anchor, "0.603960394859314", expected);
        workspace.Rehash(HiggsDump, Dump);
        workspace.CreateResults(HiggsDump);
        ConformanceWorkspace.EditDump(workspace.ResultFile(HiggsDump, Dump), "header", Anchor, expected, actual);

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(same ? 0 : 1);
        Divergence[] divergences = same ? [] : [new("preprocessing", null, Dump, "header.starting_approx[0]", expected, actual)];
        Divergences(workspace.ReadReport(HiggsDump)).Should().Equal(divergences);
    }

    // ----- Equivalent choice ---------------------------------------------------------------------

    /// <summary>
    /// The results choose another split of the first choice. The case still fails; it is marked when the
    /// scores of the reference that decide between the two splits match by AD-22.
    /// </summary>
    [TestCaseSource(nameof(Choices))]
    public void Run_OtherChosenSplit_IsMarkedOnlyForAnEquivalentChoice(Choice choice)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        foreach (var (anchor, oldText, newText) in choice.ReferenceScores)
        {
            ConformanceWorkspace.EditDump(workspace.FixtureFile(HiggsDump, Dump), FirstSplit, anchor, oldText, newText);
        }

        workspace.Rehash(HiggsDump, Dump);
        workspace.CreateResults(HiggsDump);
        ConformanceWorkspace.EditDump(workspace.ResultFile(HiggsDump, Dump), FirstSplit, "\"chosen\":{", "\"type\":\"float\",\"feature\":7,\"bin\":6,\"border\":1.2186778", choice.Chosen);

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(HiggsDump);
        ((string?)report["status"]).Should().Be("failed");
        ((bool)report["exception_candidate"]!).Should().Be(choice.Marked);
        var first = First(report);
        (first.Stage, first.Iteration, first.File).Should().Be(("split", 1, Dump));
        first.Path.Should().StartWith("split[iteration=1,depth=0].chosen.");
        run.Error.Should().HaveCount(2);
        run.Error[0].Should().StartWith("higgs-rmse-dump: failed at split, iteration 1: dump.jsonl.gz split[iteration=1,depth=0].chosen.");
        run.Error[0].EndsWith(Marker, StringComparison.Ordinal).Should().Be(choice.Marked);
        run.Error[1].Should().Be(Failed);
    }

    /// <summary>A divergence at an earlier stage, or a score beyond tolerance in the record, removes the mark.</summary>
    [TestCase("header", "\"starting_approx\":[", "0.603960394859314", "0.6039604", "preprocessing")]
    [TestCase(FirstSplit, "\"score_before_split\":", "0.0", "0.5", "split")]
    public void Run_EquivalentChoiceWithAnotherDivergence_IsNotMarked(string record, string anchor, string oldText, string newText, string stage)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        // The gain of candidate 26 comes to match the gain of the chosen candidate 7.
        ConformanceWorkspace.EditDump(workspace.FixtureFile(HiggsDump, Dump), FirstSplit, "\"chosen\":false", "\"gain\":1.4786046692061867", "\"gain\":1.842053622");
        workspace.Rehash(HiggsDump, Dump);
        workspace.CreateResults(HiggsDump);
        var results = workspace.ResultFile(HiggsDump, Dump);
        ConformanceWorkspace.EditDump(results, FirstSplit, "\"chosen\":{", "\"feature\":7,\"bin\":6,\"border\":1.2186778", "\"feature\":26,\"bin\":5,\"border\":1.1256684");
        ConformanceWorkspace.EditDump(results, record, anchor, oldText, newText);

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(HiggsDump);
        ((bool)report["exception_candidate"]!).Should().BeFalse();
        First(report).Stage.Should().Be(stage);
        run.Error[0].Should().NotContain(Marker);
    }

    /// <summary>
    /// The mark stays when the record of the split differs only in what follows from the equivalent choice,
    /// also when the tree of the iteration record holds the chosen split.
    /// </summary>
    [TestCaseSource(nameof(DifferencesThatFollowFromTheChoice))]
    public void Run_EquivalentChoiceWithWhatFollowsFromIt_IsMarked(RecordChange change)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        ArrangeEquivalentChoice(workspace, change.OneCandidate);
        var results = workspace.ResultFile(HiggsDump, Dump);
        ConformanceWorkspace.EditDumpRecord(results, change.Record, change.Edit);

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(HiggsDump);
        Divergences(report).Select(divergence => divergence.Path).Should().Contain(change.Path);
        ((string?)report["status"]).Should().Be("failed");
        ((bool)report["exception_candidate"]!).Should().BeTrue();
        run.Error.Should().HaveCount(2);
        run.Error[0].Should().EndWith(Marker);
        run.Error[1].Should().Be(Failed);
    }

    /// <summary>
    /// A difference of the split record that does not follow from the equivalent choice removes the mark.
    /// </summary>
    [TestCaseSource(nameof(DifferencesThatDoNotFollowFromTheChoice))]
    public void Run_EquivalentChoiceWithAnotherDifferenceInTheRecord_IsNotMarked(RecordChange change)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        ArrangeEquivalentChoice(workspace, change.OneCandidate);
        var results = workspace.ResultFile(HiggsDump, Dump);
        ConformanceWorkspace.EditDumpRecord(results, change.Record, change.Edit);

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(HiggsDump);
        Divergences(report).Select(divergence => divergence.Path).Should().Contain(change.Path);
        ((string?)report["status"]).Should().Be("failed");
        ((bool)report["exception_candidate"]!).Should().BeFalse();
        run.Error.Should().HaveCount(2);
        run.Error[0].Should().StartWith("higgs-rmse-dump: failed at split, iteration 1: dump.jsonl.gz ").And.NotContain(Marker);
        run.Error[1].Should().Be(Failed);
    }

    // ----- Structure -----------------------------------------------------------------------------

    /// <summary>A missing file is named, at the stage of its kind.</summary>
    [TestCase(HiggsDump, Model, "preprocessing")]
    [TestCase(HiggsDump, Dump, "preprocessing")]
    [TestCase(HiggsDump, Predictions, "prediction")]
    [TestCase(HiggsDump, LeafIndexes, "tree")]
    [TestCase(DepthError, ErrorFile, "preprocessing")]
    public void Run_MissingResultFile_FailsWithItsName(string name, string file, string stage)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(name);
        workspace.CreateResults(name);
        File.Delete(workspace.ResultFile(name, file));

        // Act
        var run = workspace.Compare(name);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(name)).Should().Equal(new Divergence(stage, null, file, string.Empty, Present, Absent));
        run.Error[0].Should().StartWith($"{name}: failed at {stage}: {file} ");
    }

    /// <summary>An unknown extra file is a divergence.</summary>
    [Test]
    public void Run_ExtraResultFile_FailsWithItsName()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        File.WriteAllText(workspace.ResultFile(Higgs, "extra.txt"), "extra");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Higgs)).Should().Equal(new Divergence("preprocessing", null, "extra.txt", string.Empty, Absent, Present));
    }

    /// <summary>Without the directory of a case every file is missing.</summary>
    [Test]
    public void Run_NoResultDirectoryOfTheCase_FailsForEveryFile()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        Directory.CreateDirectory(workspace.Results);

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Higgs)).Should().BeEquivalentTo(
        [
            new Divergence("preprocessing", null, Model, string.Empty, Present, Absent),
            new Divergence("tree", null, LeafIndexes, string.Empty, Present, Absent),
            new Divergence("prediction", null, Predictions, string.Empty, Present, Absent),
        ]);
    }

    /// <summary>Success in place of the expected error fails and names the files.</summary>
    [Test]
    public void Run_SuccessInPlaceOfAnError_FailsWithBothNames()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(DepthError, Higgs);
        workspace.CreateResults(DepthError);
        File.Delete(workspace.ResultFile(DepthError, ErrorFile));
        File.Copy(workspace.FixtureFile(Higgs, Model), workspace.ResultFile(DepthError, Model));

        // Act
        var run = workspace.Compare(DepthError);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(DepthError)).Should().BeEquivalentTo(
        [
            new Divergence("preprocessing", null, ErrorFile, string.Empty, Present, Absent),
            new Divergence("preprocessing", null, Model, string.Empty, Absent, Present),
        ]);
    }

    /// <summary>An error in place of the expected success fails and names the files.</summary>
    [Test]
    public void Run_ErrorInPlaceOfSuccess_FailsWithEveryName()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(DepthError, Higgs);
        Directory.CreateDirectory(Path.Combine(workspace.Results, Higgs));
        File.Copy(workspace.FixtureFile(DepthError, ErrorFile), workspace.ResultFile(Higgs, ErrorFile));

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Higgs)).Select(divergence => (divergence.File, divergence.Expected, divergence.Actual))
            .Should().BeEquivalentTo(
            [
                (ErrorFile, Absent, Present),
                (Model, Present, Absent),
                (LeafIndexes, Present, Absent),
                (Predictions, Present, Absent),
            ]);
    }

    /// <summary>A missing or extra row is a difference of the row count.</summary>
    [TestCase(false, "100")]
    [TestCase(true, "102")]
    public void Run_OtherNumberOfRows_FailsAtRows(bool addRow, string actual)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var path = workspace.ResultFile(Higgs, Predictions);
        var lines = File.ReadAllText(path).Split('\n', StringSplitOptions.RemoveEmptyEntries).ToList();
        if (addRow)
        {
            lines.Add(lines[^1]);
        }
        else
        {
            lines.RemoveAt(lines.Count - 1);
        }

        File.WriteAllText(path, string.Concat(lines.Select(line => line + "\n")));

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        First(workspace.ReadReport(Higgs))
            .Should().Be(new Divergence("prediction", null, Predictions, "rows (length)", "101", actual));
    }

    /// <summary>A missing or extra column changes the header.</summary>
    [TestCase(false)]
    [TestCase(true)]
    public void Run_OtherColumns_FailsAtTheHeader(bool addColumn)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Adult);
        workspace.CreateResults(Adult);
        var path = workspace.ResultFile(Adult, Predictions);
        var lines = File.ReadAllText(path).Split('\n', StringSplitOptions.RemoveEmptyEntries)
            .Select((line, index) => (Line: line, Added: index == 0 ? "\tUnknown" : "\t0"))
            .Select(row => addColumn ? row.Line + row.Added : row.Line[..row.Line.LastIndexOf('\t')]);
        File.WriteAllText(path, string.Concat(lines.Select(line => line + "\n")));

        // Act
        var run = workspace.Compare(Adult);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Adult)).Should().Contain(divergence =>
            divergence.Stage == "prediction" && divergence.File == Predictions && divergence.Path == "header");
    }

    /// <summary>A missing or extra JSON field is named.</summary>
    [TestCase("\"step\": \"fit\",", "", "step", Present, Absent)]
    [TestCase("\"step\": \"fit\",", "\"step\": \"fit\", \"signal\": 9,", "signal", Absent, Present)]
    public void Run_MissingOrExtraField_FailsWithItsPath(string oldText, string newText, string path, string expected, string actual)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(DepthError);
        workspace.CreateResults(DepthError);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(DepthError, ErrorFile), "{", oldText, newText);

        // Act
        var run = workspace.Compare(DepthError);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(DepthError))
            .Should().Equal(new Divergence("preprocessing", null, ErrorFile, path, expected, actual));
    }

    /// <summary>A missing element of an array is a difference of its length.</summary>
    [Test]
    public void Run_MissingElementOfABorderList_FailsWithTheLengths()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.EditJson(workspace.ResultFile(Higgs, Model),
            model => model["features_info"]!["float_features"]![0]!["borders"]!.AsArray().RemoveAt(4));

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        First(workspace.ReadReport(Higgs)).Should().Be(
            new Divergence("quantization", null, Model, "features_info.float_features[0].borders (length)", "5", "4"));
    }

    /// <summary>A field that the contract does not know is compared exactly, never skipped.</summary>
    [Test]
    public void Run_UnknownFieldWithinTolerance_FailsExactly()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.FixtureFile(Higgs, Model), "\"model_info\"", "{", "{\"custom_value\": 1,");
        workspace.Rehash(Higgs, Model);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), "\"custom_value\"", "1", "1.0000000001");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(Higgs);
        Divergences(report).Should().Equal(new Divergence("preprocessing", null, Model, "model_info.custom_value", "1", "1.0000000001"));
        Errors(report["first_divergence"]!).Should().Equal(NoErrors);
    }

    /// <summary>A missing record of the dump is a divergence of its iteration.</summary>
    [TestCase("split:2:1", "split", 2)]
    [TestCase("iteration:5", "tree", 5)]
    public void Run_MissingDumpRecord_FailsAtItsIteration(string record, string stage, int iteration)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        workspace.CreateResults(HiggsDump);
        ConformanceWorkspace.RemoveDumpRecord(workspace.ResultFile(HiggsDump, Dump), record);

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        var first = First(workspace.ReadReport(HiggsDump));
        first.Should().Be(new Divergence(stage, iteration, Dump, first.Path, Present, Absent));
    }

    /// <summary>An unreadable result file is a divergence, not an impossible run.</summary>
    [TestCase(HiggsDump, Model, "{")]
    [TestCase(HiggsDump, Dump, "not gzip")]
    [TestCase(DepthError, ErrorFile, "{\"step\": \"fit\", \"step\": \"fit\"}")]
    public void Run_UnreadableResultFile_FailsWithItsName(string name, string file, string content)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(name);
        workspace.CreateResults(name);
        File.WriteAllText(workspace.ResultFile(name, file), content);

        // Act
        var run = workspace.Compare(name);

        // Assert
        run.ExitCode.Should().Be(1);
        run.Error.Should().HaveCount(2);
        run.Error[1].Should().Be(Failed);
        First(workspace.ReadReport(name)).File.Should().Be(file);
    }

    /// <summary>
    /// The content of a dump is UTF-8 without a byte order mark; the same text with a mark or in UTF-16 is
    /// unreadable.
    /// </summary>
    [TestCase("utf-8")]
    [TestCase("utf-16")]
    [TestCase("utf-16BE")]
    public void Run_DumpWithByteOrderMark_FailsAsUnreadable(string encoding)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        workspace.CreateResults(HiggsDump);
        ConformanceWorkspace.RecodeDump(workspace.ResultFile(HiggsDump, Dump), Encoding.GetEncoding(encoding));

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(HiggsDump);
        Divergences(report).Select(divergence => (divergence.File, divergence.Path, divergence.Actual))
            .Should().Equal((Dump, string.Empty, Unreadable));
        run.Error.Should().HaveCount(2);
        run.Error[1].Should().Be(Failed);
    }

    /// <summary>A tolerant cell of TSV followed by NUL characters is not a number and is compared exactly.</summary>
    [TestCase("0.7647509296\0")]
    [TestCase("0.7647509296\0\0")]
    [TestCase("0.7647509299\0")]
    public void Run_TolerantCellWithTrailingNul_FailsExactly(string actual)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, Predictions), "RawFormulaVal", 0, "0.7647509296", actual);

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(Higgs);
        Divergences(report).Should().Equal(new Divergence("prediction", null, Predictions, "RawFormulaVal[0]", "0.7647509296", actual));
        Errors(report["first_divergence"]!).Should().Equal(NoErrors);
    }

    /// <summary>
    /// A value of model.json that cannot be read is a divergence, not an impossible run: every selected case
    /// is compared and reported.
    /// </summary>
    [TestCase("\"boosting_options\"", "\"Plain\"", "\"\\ud800\"", TestName = "{m}(lone surrogate in a parameter)")]
    [TestCase("\"oblivious_trees\"", "\"FloatFeature\"", "\"\\ud800\"", TestName = "{m}(lone surrogate in a split)")]
    [TestCase("\"leaf_weights\"", "17", "1e4294967296", TestName = "{m}(huge exponent in a leaf weight)")]
    [TestCase("\"boosting_options\"", "0.5", "1e4294967296", TestName = "{m}(huge exponent in a parameter)")]
    public void Run_UnreadableValueOfTheModel_FailsAndReportsEveryCase(string anchor, string oldText, string newText)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs, Adult);
        workspace.CreateResults(Higgs, Adult);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(Higgs, Model), anchor, oldText, newText);

        // Act
        var run = workspace.Compare(Higgs, Adult);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(Higgs);
        ((string?)report["status"]).Should().Be("failed");
        var first = First(report);
        (first.File, first.Actual).Should().Be((Model, Unreadable));
        ((string?)workspace.ReadReport(Adult)["status"]).Should().Be("passed");
        run.Error.Should().HaveCount(2);
        run.Error[0].Should().StartWith("higgs-rmse: failed at ").And.Contain(": model.json ").And.Contain("actual " + Unreadable);
        run.Error[1].Should().Be(Failed);
    }

    /// <summary>Without case names an item of the results that is not a case fails; with names it is not looked at.</summary>
    [Test]
    public void Run_ItemOfTheResultsThatIsNoCase_FailsOnlyWithoutCaseNames()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        Directory.CreateDirectory(Path.Combine(workspace.Results, "stray-case"));

        // Act
        var all = workspace.Compare();
        var named = workspace.Compare(Higgs);

        // Assert
        all.ExitCode.Should().Be(1);
        all.Error.Should().Contain(line => line.Contains("stray-case"));
        all.Error[^1].Should().Be(Failed);
        named.ExitCode.Should().Be(0);
    }

    // ----- First divergence ----------------------------------------------------------------------

    /// <summary>The iteration is compared before the stage.</summary>
    [Test]
    public void Run_LaterStageOfAnEarlierIteration_IsFirst()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var model = workspace.ResultFile(Higgs, Model);
        ConformanceWorkspace.EditJson(model, json =>
        {
            json["oblivious_trees"]![2]!["splits"]![0]!["float_feature_index"] = 0;
            json["oblivious_trees"]![1]!["leaf_values"]![2] = 5;
        });

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Higgs)).Select(divergence => (divergence.Stage, divergence.Iteration))
            .Should().Equal(("leaf_estimation", 2), ("split", 3));
        run.Error.Should().HaveCount(2);
        run.Error[0].Should().StartWith("higgs-rmse: failed at leaf_estimation, iteration 2: model.json oblivious_trees[1].leaf_values[2]: ");
    }

    /// <summary>Within one iteration: split, then leaf estimation, then tree.</summary>
    [Test]
    public void Run_SeveralStagesOfOneIteration_AreOrderedByStage()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, LeafIndexes), "Tree=2", 0, "0", "1");
        ConformanceWorkspace.EditJson(workspace.ResultFile(Higgs, Model), json =>
        {
            json["oblivious_trees"]![2]!["leaf_values"]![0] = 5;
            json["oblivious_trees"]![2]!["splits"]![0]!["float_feature_index"] = 0;
        });

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(Higgs);
        Divergences(report).Select(divergence => (divergence.Stage, divergence.Iteration))
            .Should().Equal(("split", 3), ("leaf_estimation", 3), ("tree", 3));
        First(report).Path.Should().Be("oblivious_trees[2].splits[0].float_feature_index");
    }

    /// <summary>
    /// What is common to the model comes before the iterations: preprocessing and the quantization that no
    /// split derives. The borders and CTR data that follow from the used splits come after all trees.
    /// </summary>
    [Test]
    public void Run_ModelWideDivergences_ComeBeforeTheIterationsExceptTheDerivedFields()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Adult);
        workspace.CreateResults(Adult);
        var model = workspace.ResultFile(Adult, Model);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Adult, LeafIndexes), "Tree=0", 0, "0", "1");
        ConformanceWorkspace.ReplaceAfter(model, "\"ctr_data\"", "\"counter_denominator\": 93", "\"counter_denominator\": 94");
        ConformanceWorkspace.EditJson(model, json =>
        {
            json["features_info"]!["float_features"]![0]!["borders"]![0] = -7;
            json["features_info"]!["float_features"]![0]!["has_nans"] = true;
            json["model_info"]!["params"]!["boosting_options"]!["iterations"] = 21;
        });

        // Act
        var run = workspace.Compare(Adult);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Adult)).Select(divergence => (divergence.Stage, divergence.Iteration, divergence.Path == "features_info.float_features[0].has_nans"))
            .Should().Equal(("preprocessing", null, false), ("quantization", null, true), ("tree", 1, false), ("quantization", null, false), ("ctr", null, false));
        run.Error[0].Should().StartWith("adult-logloss: failed at preprocessing: model.json model_info.params.boosting_options.iterations: ");
    }

    // ----- Fields derived from the used splits ---------------------------------------------------

    /// <summary>
    /// A consistent other split in the last iteration (the border list and every split_index follow it) is
    /// a divergence of that split, not of the quantization that comes with it.
    /// </summary>
    [Test]
    public void Run_ConsistentOtherFloatSplitInTheLastIteration_FailsAtSplitOfThatIteration()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        ConformanceWorkspace.EditJson(workspace.ResultFile(Higgs, Model), model => ConsistentModel.ChangeSplit(model, 19, 0, null, 1.25));

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        run.Error.Should().Equal(
            "higgs-rmse: failed at split, iteration 20: model.json oblivious_trees[19].splits[0].border: expected 1.2484242916107178, actual 1.25",
            Failed);
        var report = workspace.ReadReport(Higgs);
        var divergences = Divergences(report);
        divergences[0].Should().Be(new Divergence("split", 20, Model, "oblivious_trees[19].splits[0].border", "1.2484242916107178", "1.25"));
        First(report).Should().Be(divergences[0]);
        divergences.Skip(1).Should().OnlyContain(divergence => divergence.Iteration == null, "the rest follows from the choice");
        divergences.Skip(1).First().Should().Be(new Divergence("quantization", null, Model, "features_info.float_features[21].borders (length)", "4", "5"));
        divergences.Should().Contain(new Divergence("split", null, Model, "oblivious_trees[19].splits[0].split_index", "78", "79"));
        ((bool)report["exception_candidate"]!).Should().BeFalse();
    }

    /// <summary>The same for a CTR split: the borders of the CTR and the split_index values follow it.</summary>
    [Test]
    public void Run_ConsistentOtherCtrSplitInTheLastIteration_FailsAtSplitOfThatIteration()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Adult);
        workspace.CreateResults(Adult);
        ConformanceWorkspace.EditJson(workspace.ResultFile(Adult, Model), model => ConsistentModel.ChangeSplit(model, 19, 0, null, 4.5));

        // Act
        var run = workspace.Compare(Adult);

        // Assert
        run.ExitCode.Should().Be(1);
        run.Error.Should().Equal(
            "adult-logloss: failed at split, iteration 20: model.json oblivious_trees[19].splits[0].border: expected 10.999999046325684, actual 4.5",
            Failed);
        var divergences = Divergences(workspace.ReadReport(Adult));
        divergences[0].Should().Be(new Divergence("split", 20, Model, "oblivious_trees[19].splits[0].border", "10.999999046325684", "4.5"));
        divergences.Skip(1).Should().OnlyContain(divergence => divergence.Iteration == null, "the rest follows from the choice");
        divergences.Skip(1).First().Should().Be(new Divergence("ctr", null, Model, "features_info.ctrs[4].borders[0]", "5.999999046325684", "4.5"));
        divergences.Should().Contain(new Divergence("split", null, Model, "oblivious_trees[19].splits[0].split_index", "45", "43"));
        divergences.Should().NotContain(divergence => divergence.Path.StartsWith("ctr_data", StringComparison.Ordinal), "the CTR tables stay");
    }

    /// <summary>
    /// With equal trees a divergence of the derived fields alone still fails; it is named quantization, ctr or
    /// split without an iteration and comes after the last iteration.
    /// </summary>
    [Test]
    public void Run_DivergenceOnlyInTheDerivedFields_FailsWithoutAnIteration()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Adult);
        workspace.CreateResults(Adult);
        var model = workspace.ResultFile(Adult, Model);
        ConformanceWorkspace.ReplaceAfter(model, "\"ctr_data\"", "\"counter_denominator\": 93", "\"counter_denominator\": 94");
        ConformanceWorkspace.EditJson(model, json =>
        {
            json["features_info"]!["float_features"]![0]!["borders"]![0] = -7;
            json["features_info"]!["ctrs"]![0]!["borders"]![0] = 1.5;
            json["oblivious_trees"]![0]!["splits"]![0]!["split_index"] = 18;
        });

        // Act
        var run = workspace.Compare(Adult);

        // Assert
        run.ExitCode.Should().Be(1);
        var divergences = Divergences(workspace.ReadReport(Adult));
        divergences.Select(divergence => (divergence.Stage, divergence.Iteration))
            .Should().Equal(("quantization", null), ("ctr", null), ("ctr", null), ("split", null));
        divergences.Select(divergence => divergence.Path).Should().BeEquivalentTo(
            "features_info.float_features[0].borders[0]",
            "features_info.ctrs[0].borders[0]",
            "ctr_data[\"{\\\"identifier\\\":[{\\\"cat_feature_index\\\":10,\\\"combination_element\\\":\\\"cat_feature_value\\\"}],\\\"type\\\":\\\"Counter\\\"}\"].counter_denominator",
            "oblivious_trees[0].splits[0].split_index");
        run.Error[0].Should().StartWith("adult-logloss: failed at quantization: model.json features_info.float_features[0].borders[0]: expected 26.5, actual -7");
    }

    /// <summary>The derived fields come after the last iteration and before what follows all trees.</summary>
    [Test]
    public void Run_DerivedFieldsAndTheEndOfTheModel_AreOrderedAfterTheLastIteration()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var model = workspace.ResultFile(Higgs, Model);
        ConformanceWorkspace.ReplaceAfter(model, "learn_metrics_history", "0.43691369959764703", "0.436914");
        ConformanceWorkspace.ReplaceAfter(model, "\"scale_and_bias\"", "0.603960394859314", "0.6039604");
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, Predictions), "RawFormulaVal", 0, "0.7647509296", "0.7647509396");
        ConformanceWorkspace.EditJson(model, json =>
        {
            json["oblivious_trees"]![19]!["leaf_values"]![0] = 5;
            json["oblivious_trees"]![0]!["splits"]![0]!["split_index"] = 30;
            json["features_info"]!["float_features"]![0]!["borders"]![0] = -7;
        });

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Higgs)).Select(divergence => (divergence.Stage, divergence.Iteration))
            .Should().Equal(("leaf_estimation", 20), ("quantization", null), ("split", null), ("leaf_estimation", null), ("prediction", null), ("metric", null));
    }

    /// <summary>
    /// A consistent result of an equivalent choice stays marked: the model.json borders and split_index that
    /// follow the changed choice do not come before it.
    /// </summary>
    [TestCase(false)]
    [TestCase(true)]
    public void Run_EquivalentChoiceWithTheDerivedFieldsOfTheModel_IsMarked(bool oneCandidate)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        ArrangeEquivalentChoice(workspace, oneCandidate);
        var (feature, bin, border) = oneCandidate ? (7, 5, 0.95645833) : (26, 5, 1.1256684);
        ConformanceWorkspace.EditJson(workspace.ResultFile(HiggsDump, Model), model => ConsistentModel.ChangeSplit(model, 0, 0, feature, border));
        ConformanceWorkspace.EditDumpRecord(workspace.ResultFile(HiggsDump, Dump), "iteration:1", record => SetFirstTreeSplit(record, feature, bin, border));

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(HiggsDump);
        var divergences = Divergences(report);
        (First(report).Stage, First(report).Iteration, First(report).File).Should().Be(("split", 1, Dump));
        divergences.Should().Contain(divergence => divergence.File == Model && divergence.Path == "oblivious_trees[0].splits[0].border" && divergence.Iteration == 1);
        divergences.Should().Contain(divergence => divergence.File == Model && divergence.Stage == "quantization" && divergence.Iteration == null);
        if (oneCandidate)
        {
            // Feature 7 has one border, so the new border takes the place of the old one and split_index stays.
            divergences.Should().Contain(new Divergence("quantization", null, Model, "features_info.float_features[7].borders[0]", "1.2186777591705322", "0.95645833"));
        }
        else
        {
            // The only border of feature 7 goes away and feature 26 gains one, so split_index values shift.
            divergences.Should().Contain(divergence => divergence.File == Model && divergence.Stage == "split" && divergence.Iteration == null && divergence.Path.EndsWith(".split_index", StringComparison.Ordinal));
        }

        ((bool)report["exception_candidate"]!).Should().BeTrue();
        run.Error.Should().HaveCount(2);
        run.Error[0].Should().StartWith("higgs-rmse-dump: failed at split, iteration 1: dump.jsonl.gz split[iteration=1,depth=0].chosen.").And.EndWith(Marker);
        run.Error[1].Should().Be(Failed);
    }

    // ----- One-line values -----------------------------------------------------------------------

    /// <summary>
    /// An object or array on one side is written compactly, in one line, in the stderr line and in
    /// report.json; the other side is a different type or a scalar.
    /// </summary>
    [TestCaseSource(nameof(StructuredValues))]
    public void Run_StructuredValueOnOneSide_IsWrittenInOneLine(StructuredValue value)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(value.CaseName);
        workspace.CreateResults(value.CaseName);
        var model = workspace.ResultFile(value.CaseName, Model);
        if (value.Replacement is null)
        {
            ConformanceWorkspace.EditJson(model, json => value.Edit!(json));
        }
        else
        {
            ConformanceWorkspace.ReplaceAfter(model, value.Anchor!, value.Old!, value.Replacement);
        }

        // Act
        var run = workspace.Compare(value.CaseName);

        // Assert
        run.ExitCode.Should().Be(1);
        var first = First(workspace.ReadReport(value.CaseName));
        (first.Stage, first.Iteration, first.File, first.Path).Should().Be((value.Stage, null, Model, value.Path));
        first.Expected.Should().StartWith(value.ExpectedStart);
        if (value.Actual is not null)
        {
            first.Actual.Should().Be(value.Actual);
        }

        foreach (var text in new[] { first.Expected, first.Actual })
        {
            text.Should().NotContainAny("\n", "\r", "  ", ": ", ", ");
        }

        run.Error.Should().HaveCount(2, "the line of the divergence is one line");
        run.Error[0].Should().StartWith($"{value.CaseName}: failed at {value.Stage}: model.json {value.Path}: expected ")
            .And.Contain($"expected {first.Expected}, actual {first.Actual}");
        run.Error[1].Should().Be(Failed);
    }

    /// <summary>After all trees: model-wide leaf estimation, then predictions, then metrics.</summary>
    [Test]
    public void Run_DivergencesAfterTheTrees_FollowTheLastIteration()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var model = workspace.ResultFile(Higgs, Model);
        ConformanceWorkspace.ReplaceAfter(model, "learn_metrics_history", "0.43691369959764703", "0.436914");
        ConformanceWorkspace.ReplaceAfter(model, "\"scale_and_bias\"", "0.603960394859314", "0.6039604");
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, Predictions), "RawFormulaVal", 0, "0.7647509296", "0.7647509396");
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, LeafIndexes), "Tree=19", 0, "42", "43");

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(Higgs)).Select(divergence => (divergence.Stage, divergence.Iteration))
            .Should().Equal(("tree", 20), ("leaf_estimation", null), ("prediction", null), ("metric", null));
    }

    /// <summary>Within one iteration and stage the dump comes before model.json.</summary>
    [Test]
    public void Run_SameStageInDumpAndModel_ListsTheDumpFirst()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        workspace.CreateResults(HiggsDump);
        ConformanceWorkspace.ReplaceAfter(workspace.ResultFile(HiggsDump, Model), "\"splits\"", "1.2186777591705322", "1.5");
        ConformanceWorkspace.EditDump(workspace.ResultFile(HiggsDump, Dump), FirstSplit, "\"best\":", "\"gain\":-0.041554479522449506", "\"gain\":-0.04155448");

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(HiggsDump)).Select(divergence => divergence.File).Should().Equal(Dump, Model);
    }

    /// <summary>Within one iteration and stage the dump comes before leaf_indexes.tsv.</summary>
    [Test]
    public void Run_SameStageInDumpAndLeafIndexes_ListsTheDumpFirst()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(HiggsDump);
        workspace.CreateResults(HiggsDump);
        ConformanceWorkspace.SetCell(workspace.ResultFile(HiggsDump, LeafIndexes), "Tree=0", 0, "4", "5");
        ConformanceWorkspace.EditDump(workspace.ResultFile(HiggsDump, Dump), "iteration:1", "\"rng\"", "\"call_count\":401", "\"call_count\":402");

        // Act
        var run = workspace.Compare(HiggsDump);

        // Assert
        run.ExitCode.Should().Be(1);
        Divergences(workspace.ReadReport(HiggsDump)).Select(divergence => divergence.File).Should().Equal(Dump, LeafIndexes);
    }

    /// <summary>The diff keeps the first 100 divergences in stage order and counts all of them.</summary>
    [Test]
    public void Run_MoreThanOneHundredDivergences_KeepsTheFirstOneHundred()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var path = workspace.ResultFile(Higgs, LeafIndexes);
        var lines = File.ReadAllText(path).Split('\n', StringSplitOptions.RemoveEmptyEntries)
            .Select((line, index) => index == 0
                ? line
                : string.Join('\t', line.Split('\t').Select((cell, column) => column == 0 ? cell : "1000")))
            .ToArray();
        File.WriteAllText(path, string.Concat(lines.Select(line => line + "\n")));

        // Act
        var run = workspace.Compare(Higgs);

        // Assert
        run.ExitCode.Should().Be(1);
        var report = workspace.ReadReport(Higgs);
        ((int)report["divergence_count"]!).Should().Be(2020, "101 rows of 20 trees differ");
        var divergences = Divergences(report);
        divergences.Should().HaveCount(100);
        divergences[0].Should().Be(new Divergence("tree", 1, LeafIndexes, "Tree=0[0]", "30", "1000"));
        divergences[99].Path.Should().Be("Tree=0[99]");
    }

    /// <summary>One line per failed case, in the order of the arguments or else by name.</summary>
    [TestCase(new[] { HiggsDump, Higgs }, new[] { HiggsDump, Higgs })]
    [TestCase(new string[0], new[] { Higgs, HiggsDump })]
    public void Run_SeveralFailedCases_PrintsOneLineEachInOrder(string[] arguments, string[] order)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs, HiggsDump);
        workspace.CreateResults(Higgs, HiggsDump);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, LeafIndexes), "Tree=0", 0, "30", "31");
        ConformanceWorkspace.SetCell(workspace.ResultFile(HiggsDump, LeafIndexes), "Tree=0", 0, "4", "5");

        // Act
        var run = workspace.Compare(arguments);

        // Assert
        run.ExitCode.Should().Be(1);
        IEnumerable<string> prefixes = [.. order, "conformance"];
        run.Error.Select(line => line.Split(':')[0]).Should().Equal(prefixes);
        run.Error[^1].Should().Be(Failed);
    }

    /// <summary>A passed case next to a failed one gets its own report.</summary>
    [Test]
    public void Run_PassedAndFailedCase_ReportsEach()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs, DepthError);
        workspace.CreateResults(Higgs, DepthError);
        ConformanceWorkspace.SetCell(workspace.ResultFile(Higgs, LeafIndexes), "Tree=0", 0, "30", "31");

        // Act
        var run = workspace.Compare();

        // Assert
        run.ExitCode.Should().Be(1);
        run.Error.Should().Equal("higgs-rmse: failed at tree, iteration 1: leaf_indexes.tsv Tree=0[0]: expected 30, actual 31", Failed);
        ((string?)workspace.ReadReport(DepthError)["status"]).Should().Be("passed");
        ((string?)workspace.ReadReport(Higgs)["status"]).Should().Be("failed");
    }

    // ----- Impossible runs -----------------------------------------------------------------------

    /// <summary>Unknown, repeated and valueless arguments, a tolerance option among them, end the run.</summary>
    [TestCase(Higgs, "--tolerance", "1e-3")]
    [TestCase(Higgs, "--atol", "1")]
    [TestCase(Higgs, "--relative-tolerance=0.1")]
    [TestCase(Higgs, "--verbose")]
    [TestCase("no-such-case")]
    [TestCase(Higgs, Higgs)]
    [TestCase(Higgs, "--results")]
    public void Run_BadArguments_IsImpossible(params string[] arguments)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);

        // Act
        var run = workspace.Run(["--out", workspace.Out, .. arguments]);

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary><c>--out</c> without a value ends the run.</summary>
    [Test]
    public void Run_OutWithoutValue_IsImpossible()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);

        // Act
        var run = workspace.Run(Higgs, "--out");

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>A repeated option ends the run.</summary>
    [TestCase("--out")]
    [TestCase("--results")]
    public void Run_RepeatedOption_IsImpossible(string option)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var value = option == "--out" ? workspace.Out : workspace.Results;

        // Act
        var run = workspace.Run("--out", workspace.Out, "--results", workspace.Results, option, value);

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary><c>--results</c> has to be a directory.</summary>
    [TestCase(false)]
    [TestCase(true)]
    public void Run_ResultsThatAreNoDirectory_IsImpossible(bool isFile)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        var results = isFile ? workspace.FixtureFile(Higgs, Model) : workspace.Results;

        // Act
        var run = workspace.RunToOut("--results", results);

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>No descriptions, or no directory of them, is an error and never a success.</summary>
    [TestCase(false)]
    [TestCase(true)]
    public void Run_NoDescriptions_IsImpossible(bool removeDirectory)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace();
        if (removeDirectory)
        {
            Directory.Delete(Path.Combine(workspace.Root, "reference"), recursive: true);
        }

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>
    /// A description that breaks the rules of reference/README.md ends the run. The manifest is changed the
    /// same way, so only the check of the description can reject it.
    /// </summary>
    [TestCase("tolerance", "1e-3")]
    [TestCase("atol", "1")]
    [TestCase("comparison_policy", "\"exact\"")]
    [TestCase("backend", "\"gpu\"")]
    [TestCase("operation", "\"predict\"")]
    [TestCase("seed", "-1")]
    [TestCase("threads", "0")]
    [TestCase("dump", "\"yes\"")]
    [TestCase("expected", "{\"outcome\": \"maybe\"}")]
    [TestCase("expected", "{\"outcome\": \"success\", \"tolerance\": 1}")]
    [TestCase("parameters", "{\"fit\": {\"iterations\": 20}, \"prediction_types\": [\"RawFormulaVal\"]}")]
    [TestCase("parameters", "{\"fit\": {\"loss_function\": \"RMSE\", \"random_seed\": 1}, \"prediction_types\": [\"RawFormulaVal\"]}")]
    [TestCase("parameters", "{\"fit\": {\"loss_function\": \"RMSE\"}, \"prediction_types\": [\"Class\"]}")]
    [TestCase("parameters", "{\"fit\": {\"loss_function\": \"RMSE\"}, \"prediction_types\": [\"RawFormulaVal\"], \"tolerance\": 1}")]
    public void Run_InvalidDescription_IsImpossible(string field, string value)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.EditJson(workspace.DescriptionPath(Higgs), description => description[field] = JsonNode.Parse(value));
        ConformanceWorkspace.EditJson(workspace.FixtureFile(Higgs, Manifest), manifest =>
        {
            if (field is "comparison_policy" or "backend" or "operation" or "seed" or "threads" or "expected" or "parameters")
            {
                manifest[field] = JsonNode.Parse(value);
            }
        });

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>An unknown field inside the dataset of a description ends the run.</summary>
    [Test]
    public void Run_UnknownDatasetField_IsImpossible()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.EditJson(workspace.DescriptionPath(Higgs), description => description["dataset"]!["tolerance"] = 1);

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>A missing required field of a description ends the run.</summary>
    [TestCase("dataset")]
    [TestCase("operation")]
    [TestCase("parameters")]
    [TestCase("seed")]
    [TestCase("backend")]
    [TestCase("threads")]
    [TestCase("expected")]
    [TestCase("comparison_policy")]
    public void Run_DescriptionWithoutRequiredField_IsImpossible(string field)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.EditJson(workspace.DescriptionPath(Higgs), description => description.Remove(field));

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>A repeated field and a file that is not JSON end the run.</summary>
    [TestCase("\"seed\": 0,", "\"seed\": 0, \"seed\": 0,")]
    [TestCase("\"seed\": 0,", "\"seed\": ,")]
    public void Run_UnreadableDescription_IsImpossible(string oldText, string newText)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.ReplaceAfter(workspace.DescriptionPath(Higgs), "{", oldText, newText);

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>A fixture that does not match its description through the manifest ends the run.</summary>
    [TestCase("case", "\"other\"")]
    [TestCase("operation", "\"predict\"")]
    [TestCase("backend", "\"gpu\"")]
    [TestCase("threads", "2")]
    [TestCase("seed", "1")]
    [TestCase("parameters", "{\"fit\": {\"loss_function\": \"RMSE\", \"iterations\": 21}, \"prediction_types\": [\"RawFormulaVal\"]}")]
    [TestCase("expected", "{\"outcome\": \"error\"}")]
    [TestCase("comparison_policy", "\"exact\"")]
    [TestCase("dataset", "\"adult\"")]
    [TestCase("inputs", "{}")]
    public void Run_ManifestThatDiffersFromTheDescription_IsImpossible(string field, string value)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        ConformanceWorkspace.EditJson(workspace.FixtureFile(Higgs, Manifest), manifest => manifest[field] = JsonNode.Parse(value));

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>Missing, unreadable, changed or extra fixture files end the run.</summary>
    [TestCase("no directory")]
    [TestCase("no manifest")]
    [TestCase("unreadable manifest")]
    [TestCase("missing output")]
    [TestCase("other SHA-256")]
    [TestCase("extra file")]
    public void Run_BrokenFixtures_IsImpossible(string damage)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        switch (damage)
        {
            case "no directory":
                Directory.Delete(workspace.FixtureDirectory(Higgs), recursive: true);
                break;
            case "no manifest":
                File.Delete(workspace.FixtureFile(Higgs, Manifest));
                break;
            case "unreadable manifest":
                File.WriteAllText(workspace.FixtureFile(Higgs, Manifest), "{");
                break;
            case "missing output":
                File.Delete(workspace.FixtureFile(Higgs, Predictions));
                break;
            case "other SHA-256":
                ConformanceWorkspace.SetCell(workspace.FixtureFile(Higgs, Predictions), "RawFormulaVal", 0, "0.7647509296", "0.7647509297");
                break;
            default:
                File.WriteAllText(workspace.FixtureFile(Higgs, "extra.txt"), "extra");
                break;
        }

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>A dump in only one of the description and the outputs of the manifest ends the run.</summary>
    [TestCase(Higgs, true)]
    [TestCase(HiggsDump, false)]
    public void Run_DumpInOnlyOneOfDescriptionAndFixtures_IsImpossible(string name, bool dump)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(name);
        ConformanceWorkspace.EditJson(workspace.DescriptionPath(name), description => description["dump"] = dump);

        // Act
        var run = workspace.RunToOut();

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>Without case names a fixture directory without a description ends the run.</summary>
    [Test]
    public void Run_FixturesWithoutDescription_IsImpossibleOnlyWithoutCaseNames()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs, DepthError);
        File.Delete(workspace.DescriptionPath(DepthError));

        // Act
        var all = workspace.RunToOut();
        var written = Directory.Exists(workspace.Out);
        var named = workspace.RunToOut(Higgs);

        // Assert
        all.ExitCode.Should().Be(2);
        all.Error.Should().ContainSingle().Which.Should().StartWith("error: ");
        written.Should().BeFalse();
        named.ExitCode.Should().Be(0);
    }

    /// <summary>All selected cases are checked before the first comparison and write.</summary>
    [Test]
    public void Run_SecondSelectedCaseBroken_WritesNothing()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs, DepthError);
        File.Delete(workspace.FixtureFile(DepthError, Manifest));

        // Act
        var run = workspace.RunToOut(Higgs, DepthError);

        // Assert
        ShouldBeImpossible(run, workspace);
    }

    /// <summary>The command has no way to write into the golden fixtures or into reference/.</summary>
    [TestCase("tests", "TestData")]
    [TestCase("tests", "TestData", "higgs-rmse")]
    [TestCase("tests", "TestData", "new")]
    [TestCase("reference")]
    [TestCase("reference", "cases")]
    [TestCase("artifacts", "..", "tests", "TestData")]
    [TestCase("artifacts", "..", "reference")]
    public void Run_OutInsideAProtectedDirectory_IsImpossibleAndWritesNothing(params string[] segments)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        var before = ConformanceWorkspace.Snapshot(workspace.Root);

        // Act
        var run = workspace.Run("--out", Path.Combine([workspace.Root, .. segments]));

        // Assert
        ShouldBeImpossible(run, workspace);
        ConformanceWorkspace.Snapshot(workspace.Root).Should().Equal(before);
    }

    /// <summary>A case name that leads from <c>--out</c> into a protected directory ends the run.</summary>
    [Test]
    public void Run_CaseNameThatLeadsIntoAProtectedDirectory_IsImpossible()
    {
        // Arrange
        using var workspace = new ConformanceWorkspace();
        workspace.CopyCase(Higgs, "reference");
        var before = ConformanceWorkspace.Snapshot(workspace.Root);

        // Act
        var run = workspace.Run("--out", workspace.Root, "reference");

        // Assert
        ShouldBeImpossible(run, workspace);
        ConformanceWorkspace.Snapshot(workspace.Root).Should().Equal(before);
    }

    /// <summary><c>--out</c> must not overlap <c>--results</c> in either direction.</summary>
    [TestCase("same")]
    [TestCase("out inside results")]
    [TestCase("results inside out")]
    public void Run_OutOverlappingResults_IsImpossibleAndKeepsTheResults(string overlap)
    {
        // Arrange
        using var workspace = new ConformanceWorkspace(Higgs);
        workspace.CreateResults(Higgs);
        var output = overlap switch
        {
            "same" => workspace.Results,
            "out inside results" => Path.Combine(workspace.Results, "out"),
            _ => Path.GetDirectoryName(workspace.Results)!,
        };
        var before = ConformanceWorkspace.Snapshot(workspace.Results);

        // Act
        var run = workspace.Run("--results", workspace.Results, "--out", output);

        // Assert
        run.ExitCode.Should().Be(2);
        run.Error.Should().ContainSingle().Which.Should().StartWith("error: ");
        ConformanceWorkspace.Snapshot(workspace.Results).Should().Equal(before);
        File.Exists(Path.Combine(output, Higgs, "report.json")).Should().BeFalse();
    }

    // ----- Cases of the parameterized tests ------------------------------------------------------

    private static IEnumerable<TestCaseData> ExactModelDistortions()
    {
        yield return Case("leaf weight", new Distortion(Higgs, "\"leaf_weights\"", "17", "17.000000001", new Place("leaf_estimation", 1, "oblivious_trees[0].leaf_weights[0]")));
        yield return Case("float border", new Distortion(Higgs, "\"float_features\"", "0.30324608087539673", "0.3032460809", new Place("quantization", null, "features_info.float_features[0].borders[0]")));
        yield return Case("model parameter", new Distortion(Higgs, "\"boosting_options\"", "0.5", "0.5000000001", new Place("preprocessing", null, "model_info.params.boosting_options.learning_rate")));
    }

    private static IEnumerable<TestCaseData> ExactDumpDistortions()
    {
        yield return Case("header RNG seed", new DumpDistortion("header", "\"seed1\":", "16483534760593850368", "16483534760593850369", new Place("preprocessing", null, "header.rng.seed1")));
        yield return Case("iteration RNG state", new DumpDistortion("iteration:3", "\"call_count\":", "1225", "1226", new Place("tree", 3, "iteration[3].rng.call_count")));
        yield return Case("features checksum", new DumpDistortion("header", "\"features_checksum\":", "939914646", "939914647", new Place("quantization", null, "header.features_checksum")));
        yield return Case("tree split", new DumpDistortion("iteration:1", "\"tree\"", "1.2186778", "1.218677800001", new Place("split", 1, "iteration[1].tree.splits[0].border")));
        yield return Case("leaf weight", new DumpDistortion("iteration:1", "\"leaf_weights\":[", "23.0", "23.00000001", new Place("leaf_estimation", 1, "iteration[1].leaf_weights[0]")));
    }

    private static IEnumerable<TestCaseData> TolerantDistortions()
    {
        yield return Case("leaf value", new TolerantDistortion(new(Higgs, Model, "\"leaf_values\""), "-0.10668316781520844", "-0.106683167815", "-0.1066832", new("leaf_estimation", 1, "oblivious_trees[0].leaf_values[0]")));
        yield return Case("bias", new TolerantDistortion(new(Higgs, Model, "\"scale_and_bias\""), "0.603960394859314", "0.60396039486", "0.6039604", new("leaf_estimation", null, "scale_and_bias[1][0]")));
        yield return Case("metric history", new TolerantDistortion(new(Higgs, Model, "learn_metrics_history"), "0.43691369959764703", "0.436913699598", "0.436914", new("metric", null, "model_info.training.metrics.learn_metrics_history[0].RMSE")));
        yield return Case("best metric", new TolerantDistortion(new(Higgs, Model, "learn_best_error"), "0.06813891255468571", "0.068138912555", "0.0681389", new("metric", null, "model_info.training.metrics.learn_best_error.RMSE")));
        yield return Case("raw prediction", new TolerantDistortion(new(Higgs, Predictions, "RawFormulaVal"), "0.7647509296", "0.7647509299", "0.7647509396", new("prediction", null, "RawFormulaVal[0]")));
        yield return Case("probability", new TolerantDistortion(new(Adult, Predictions, "Probability"), "0.8888396303", "0.8888396304", "0.8888396403", new("prediction", null, "Probability[0]")));
        yield return Case("class raw prediction", new TolerantDistortion(new(Multiclass, Predictions, "RawFormulaVal:Class=1"), "-0.4589297427", "-0.4589297429", "-0.4589297527", new("prediction", null, "RawFormulaVal:Class=1[0]")));
        yield return Case("dump candidate gain", new TolerantDistortion(new(HiggsDump, Dump, "\"gain\":", FirstSplit), "-0.041554479522449506", "-0.0415544795225", "-0.04155448", new("split", 1, "split[iteration=1,depth=0].candidates[0].best.gain")));
        yield return Case("dump bin score", new TolerantDistortion(new(HiggsDump, Dump, "\"bins\":[[0,0,0.45001936,", FirstSplit), "0.3517786011910148", "0.351778601191", "0.3517787", new("split", 1, "split[iteration=1,depth=0].candidates[0].features[0].bins[0][3]")));
        yield return Case("dump score before split", new TolerantDistortion(new(HiggsDump, Dump, "\"score_before_split\":", "split:1:1"), "1.8420536221978812", "1.842053622", "1.84205363", new("split", 1, "split[iteration=1,depth=1].score_before_split")));
        yield return Case("dump leaf value", new TolerantDistortion(new(HiggsDump, Dump, "\"leaf_values\":[[", "iteration:2"), "-0.054599435435311795", "-0.054599435435", "-0.0545995", new("leaf_estimation", 2, "iteration[2].leaf_values[0][3]")));
        yield return Case("dump starting approx", new TolerantDistortion(new(HiggsDump, Dump, "\"starting_approx\":[", "header"), "0.603960394859314", "0.60396039486", "0.6039604", new("preprocessing", null, "header.starting_approx[0]")));
    }

    private static IEnumerable<TestCaseData> StructuredValues()
    {
        const string Borders = "features_info.float_features[0].borders[0]";
        const string FirstBorders = "[{\"borders\":[0.30324608087539673,0.3062657117843628,";
        yield return Case("array replaced by a number", new StructuredValue(
            Higgs, "quantization", "features_info.float_features", FirstBorders, "5", null, null, null, json => json["features_info"]!["float_features"] = 5));
        yield return Case("object replaced by null", new StructuredValue(
            Adult, "ctr", "ctr_data", "{\"{", "null", null, null, null, json => json["ctr_data"] = null));
        yield return Case("number replaced by an object", new StructuredValue(
            Higgs, "quantization", Borders, "0.30324608087539673", "{\"a\":[1,2]}", "\"float_features\"", "0.30324608087539673", "{\n    \"a\": [\n      1,\n      2\n    ]\n  }", null));
        yield return Case("number replaced by an array", new StructuredValue(
            Higgs, "quantization", Borders, "0.30324608087539673", "[1,2]", "\"float_features\"", "0.30324608087539673", "[\n 1,\n 2\n ]", null));
    }

    private static IEnumerable<TestCaseData> Choices()
    {
        // The first choice of higgs-rmse-dump: the reference takes bin 6 of feature 7 (candidate 7, gain
        // 1.8420536221978812, drawn bin score 1.149929001896075).
        const string Other = "\"type\":\"float\",\"feature\":26,\"bin\":5,\"border\":1.1256684";
        const string NotBest = "\"type\":\"float\",\"feature\":26,\"bin\":6,\"border\":1.2135386";
        const string Neighbour = "\"type\":\"float\",\"feature\":7,\"bin\":5,\"border\":0.95645833";
        var gain = ("\"chosen\":false", "\"gain\":1.4786046692061867", "\"gain\":1.842053622");
        yield return Case("candidates with matching gains", new Choice([gain], Other, true));
        yield return Case("candidates with other gains", new Choice([("\"chosen\":false", "\"gain\":1.4786046692061867", "\"gain\":1.84205363")], Other, false));
        yield return Case("candidates as the reference has them", new Choice([], Other, false));
        yield return Case("bins of one candidate with matching scores", new Choice([("\"bins\"", "0.9548361892959663]", "1.149929002]")], Neighbour, true));
        yield return Case("bins of one candidate with other scores", new Choice([("\"bins\"", "0.9548361892959663]", "1.14992901]")], Neighbour, false));
        yield return Case("not the best bin, other score", new Choice([gain], NotBest, false));
        yield return Case("not the best bin, matching score", new Choice([gain, ("\"bins\"", "1.0808591205833997]", "1.26619553958]")], NotBest, true));
    }

    private static IEnumerable<TestCaseData> DifferencesThatFollowFromTheChoice()
    {
        yield return InRecord("chosen flags of the candidates", false, "candidates[26].chosen", record =>
        {
            record["candidates"]![7]!["chosen"] = false;
            record["candidates"]![26]!["chosen"] = true;
        });
        yield return InRecord("removed split", false, "removed", record => record["removed"] = JsonNode.Parse(
            "{\"index\":0,\"split\":{\"type\":\"float\",\"feature\":26,\"bin\":5,\"border\":1.1256684}}"));
        yield return InRecord("best bin and split of the one candidate", true, "candidates[7].best.split.border", record =>
        {
            var best = record["candidates"]![7]!["best"]!;
            best["bin"] = 5;
            best["split"]!["bin"] = 5;
            best["split"]!["border"] = 0.95645833;
        });
        yield return Case("tree of the iteration, two candidates", new RecordChange(
            false, "iteration:1", "iteration[1].tree.splits[0].feature", record => SetFirstTreeSplit(record, 26, 5, 1.1256684)));
        yield return Case("tree of the iteration, one candidate", new RecordChange(
            true, "iteration:1", "iteration[1].tree.splits[0].bin", record => SetFirstTreeSplit(record, 7, 5, 0.95645833)));
    }

    private static IEnumerable<TestCaseData> DifferencesThatDoNotFollowFromTheChoice()
    {
        const string Bins = "candidates[0].features[0].bins";
        foreach (var one in new[] { false, true })
        {
            var of = one ? ", one candidate" : ", two candidates";
            yield return InRecord("border of another candidate" + of, one, Bins + "[0][2]",
                record => record["candidates"]![0]!["features"]![0]!["bins"]![0]![2] = 0.4500194);
            yield return InRecord("bin number of another candidate" + of, one, Bins + "[0][1]",
                record => record["candidates"]![0]!["features"]![0]!["bins"]![0]![1] = 9);
            yield return InRecord("missing bin entry of another candidate" + of, one, Bins + " (length)",
                record => record["candidates"]![0]!["features"]![0]!["bins"]!.AsArray().RemoveAt(7));
            yield return InRecord("best bin of another candidate" + of, one, "candidates[0].best.bin",
                record => record["candidates"]![0]!["best"]!["bin"] = 5);
            yield return InRecord("distribution" + of, one, "distribution",
                record => record["distribution"] = "Gumbel");
            yield return InRecord("shortened candidates" + of, one, "candidates (length)",
                record => record["candidates"]!.AsArray().RemoveAt(27));
            yield return InRecord("missing score_stdev" + of, one, "score_stdev",
                record => record.Remove("score_stdev").Should().BeTrue());
            yield return InRecord("text as the score before the split" + of, one, "score_before_split",
                record => record["score_before_split"] = "n/a");
            yield return InRecord("text as a candidate score" + of, one, "candidates[0].best.score",
                record => record["candidates"]![0]!["best"]!["score"] = "n/a");
            yield return InRecord("null as a bin score" + of, one, Bins + "[0][3]",
                record => record["candidates"]![0]!["features"]![0]!["bins"]![0]![3] = null);
        }

        // Between two candidates the best bin of neither follows from the choice.
        yield return InRecord("best bin of a candidate of the choice, two candidates", false, "candidates[7].best.bin",
            record => record["candidates"]![7]!["best"]!["bin"] = 5);
        yield return InRecord("best split of a candidate of the choice, two candidates", false, "candidates[26].best.split.border",
            record => record["candidates"]![26]!["best"]!["split"]!["border"] = 1.2135386);
    }

    private static TestCaseData InRecord(string name, bool oneCandidate, string path, Action<JsonObject> edit) =>
        Case(name, new RecordChange(oneCandidate, FirstSplit, FirstSplitPath + path, edit));

    private static void SetFirstTreeSplit(JsonObject iteration, int feature, int bin, double border)
    {
        var split = iteration["tree"]!["splits"]![0]!;
        split["feature"] = feature;
        split["bin"] = bin;
        split["border"] = border;
    }

    /// <summary>
    /// The first choice of the results is an equivalent one: another candidate with a matching gain (candidate
    /// 26 for candidate 7) or another bin of candidate 7 with a matching drawn score.
    /// </summary>
    private static void ArrangeEquivalentChoice(ConformanceWorkspace workspace, bool oneCandidate)
    {
        var fixture = workspace.FixtureFile(HiggsDump, Dump);
        var (anchor, oldText, newText) = oneCandidate
            ? ("\"bins\"", "0.9548361892959663]", "1.149929002]")
            : ("\"chosen\":false", "\"gain\":1.4786046692061867", "\"gain\":1.842053622");
        ConformanceWorkspace.EditDump(fixture, FirstSplit, anchor, oldText, newText);
        workspace.Rehash(HiggsDump, Dump);
        workspace.CreateResults(HiggsDump);
        var chosen = oneCandidate
            ? "\"feature\":7,\"bin\":5,\"border\":0.95645833"
            : "\"feature\":26,\"bin\":5,\"border\":1.1256684";
        ConformanceWorkspace.EditDump(
            workspace.ResultFile(HiggsDump, Dump), FirstSplit, "\"chosen\":{", "\"feature\":7,\"bin\":6,\"border\":1.2186778", chosen);
    }

    private static void Apply(ConformanceWorkspace workspace, TolerantDistortion distortion, string value)
    {
        var (name, file, anchor, record) = distortion.Target;
        var path = workspace.ResultFile(name, file);
        if (file == Dump)
        {
            ConformanceWorkspace.EditDump(path, record, anchor, distortion.Expected, value);
        }
        else
        {
            ConformanceWorkspace.ReplaceAfter(path, anchor, distortion.Expected, value);
        }
    }

    private static TestCaseData Case<T>(string name, T value) => new TestCaseData(value).SetArgDisplayNames(name);

    private static string Text(double value) => value.ToString("R", CultureInfo.InvariantCulture);

    private static Divergence[] Divergences(JsonObject report) =>
        [.. report["divergences"]!.AsArray().Select(node => Read(node!))];

    private static Divergence First(JsonObject report) => Read(report["first_divergence"]!);

    private static Divergence Read(JsonNode node) => new(
        (string)node["stage"]!,
        (int?)node["iteration"],
        (string)node["file"]!,
        (string)node["path"]!,
        (string)node["expected"]!,
        (string)node["actual"]!);

    /// <summary>Absolute, relative and ULP error of a divergence entry.</summary>
    private static double?[] Errors(JsonNode node) =>
        [(double?)node["absolute_error"], (double?)node["relative_error"], (double?)node["ulp_error"]];

    private static void ShouldBeImpossible(CommandRun run, ConformanceWorkspace workspace)
    {
        run.ExitCode.Should().Be(2);
        run.Error.Should().ContainSingle().Which.Should().StartWith("error: ");
        run.Output.Should().BeEmpty();
        Directory.Exists(workspace.Out).Should().BeFalse("no report is written");
        Directory.Exists(Path.Combine(workspace.Root, "artifacts", "conformance")).Should().BeFalse("no report is written");
    }

    /// <summary>One divergence entry of the report, without the errors.</summary>
    public sealed record Divergence(string Stage, int? Iteration, string File, string Path, string Expected, string Actual);

    /// <summary>A place in the compared artifacts: the stage, the iteration from 1 and the path in the file.</summary>
    public sealed record Place(string Stage, int? Iteration, string Path);

    /// <summary>A change of an exact value of model.json: the reference text and the text of the results.</summary>
    public sealed record Distortion(string CaseName, string Anchor, string Expected, string Actual, Place Place);

    /// <summary>A change of an exact value of one dump record.</summary>
    public sealed record DumpDistortion(string Record, string Anchor, string Expected, string Actual, Place Place);

    /// <summary>The value that is changed: the case, the file, the text it follows and the dump record.</summary>
    public sealed record Target(string CaseName, string File, string Anchor, string Record = "header");

    /// <summary>A tolerant value of the reference with one value inside the tolerance and one outside.</summary>
    public sealed record TolerantDistortion(Target Target, string Expected, string Inside, string Outside, Place Place);

    /// <summary>
    /// A value of model.json that is an object or array on one side: where it is, what the line of the
    /// divergence starts with, and how the results change it (a JSON edit, or a text replacement).
    /// </summary>
    public sealed record StructuredValue(
        string CaseName, string Stage, string Path, string ExpectedStart, string? Actual, string? Anchor, string? Old, string? Replacement, Action<JsonObject>? Edit);

    /// <summary>
    /// Scores changed in the reference dump (anchor, old text, new text), the split that the results choose
    /// and whether this is an equivalent choice.
    /// </summary>
    public sealed record Choice((string Anchor, string Old, string New)[] ReferenceScores, string Chosen, bool Marked);

    /// <summary>
    /// A further change of one record of the results after an equivalent choice (between two candidates or
    /// two bins of one) and the path of a divergence that it gives.
    /// </summary>
    public sealed record RecordChange(bool OneCandidate, string Record, string Path, Action<JsonObject> Edit);
}
