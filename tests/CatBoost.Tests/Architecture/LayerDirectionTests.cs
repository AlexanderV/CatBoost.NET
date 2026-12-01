using System.Text.Json;
using AwesomeAssertions;
using NUnit.Framework;

namespace CatBoost.Tests.Architecture;

/// <summary>
/// ARCH-LAYERS-001: projects under src/ depend only on what is reachable from them in the diagram of
/// the architecture spine, "Design paradigm and boundaries". The rule is checked on the ProjectReference
/// graph that restore evaluated (obj/project.assets.json), because empty assemblies prove nothing.
/// </summary>
[TestFixture]
public sealed class LayerDirectionTests
{
    /// <summary>Edges of the spine diagram. Training.Cuda and Distributed are later stages.</summary>
    private static readonly Dictionary<string, string[]> Diagram = new(StringComparer.Ordinal)
    {
        ["CatBoost.Cli"] = ["CatBoost"],
        ["CatBoost.ML"] = ["CatBoost"],
        ["CatBoost"] = ["CatBoost.Training", "CatBoost.Training.Cpu", "CatBoost.Inference", "CatBoost.Analysis"],
        ["CatBoost.Analysis"] = ["CatBoost.Training", "CatBoost.Inference"],
        ["CatBoost.Training.Cpu"] = ["CatBoost.Training"],
        ["CatBoost.Training"] = ["CatBoost.Inference", "CatBoost.Features", "CatBoost.Metrics", "CatBoost.Model"],
        ["CatBoost.Inference"] = ["CatBoost.Features", "CatBoost.Model"],
        ["CatBoost.Features"] = ["CatBoost.Model"],
        ["CatBoost.Metrics"] = ["CatBoost.Data"],
        ["CatBoost.Model"] = ["CatBoost.Data"],
        ["CatBoost.Data"] = ["CatBoost.Core"],
        ["CatBoost.Core"] = [],
    };

    /// <summary>Guards the next test against passing without data.</summary>
    [Test]
    public void SourceProjects_OnDisk_AreExactlyTheModulesOfTheDiagram()
    {
        // Arrange
        var sourceDirectory = Path.Combine(FindRepositoryRoot(), "src");

        // Act
        var projects = FindSourceProjects(sourceDirectory).Select(Path.GetFileNameWithoutExtension);

        // Assert
        projects.Should().BeEquivalentTo(Diagram.Keys);
    }

    /// <summary>Every reference of a source project is reachable from it in the diagram.</summary>
    [Test]
    public void ProjectReferences_OfSourceProjects_FollowTheLayerDirection()
    {
        // Arrange
        var sourceDirectory = Path.Combine(FindRepositoryRoot(), "src");
        var projects = FindSourceProjects(sourceDirectory);
        projects.Should().NotBeEmpty("a check without projects under src/ proves nothing");

        // Act
        var violations = new List<string>();
        // A project outside the diagram is reported by the test above.
        foreach (var project in projects.Where(path => Diagram.ContainsKey(Path.GetFileNameWithoutExtension(path))))
        {
            var name = Path.GetFileNameWithoutExtension(project);
            var allowed = ReachableFrom(name);
            violations.AddRange(
                ReadProjectReferences(project)
                    .Where(reference => !allowed.Contains(reference))
                    .Select(reference => $"{name} must not reference {reference}"));
        }

        // Assert
        violations.Should().BeEmpty("dependencies follow the diagram of the architecture spine");
    }

    private static string FindRepositoryRoot()
    {
        var directory = new DirectoryInfo(TestContext.CurrentContext.TestDirectory);
        while (directory is not null && !File.Exists(Path.Combine(directory.FullName, "CatBoost.sln")))
        {
            directory = directory.Parent;
        }

        return directory?.FullName
            ?? throw new DirectoryNotFoundException("CatBoost.sln was not found above the test directory.");
    }

    private static string[] FindSourceProjects(string sourceDirectory)
    {
        return Directory.GetFiles(sourceDirectory, "*.csproj", SearchOption.AllDirectories);
    }

    private static HashSet<string> ReachableFrom(string project)
    {
        var reachable = new HashSet<string>(StringComparer.Ordinal);
        var pending = new Stack<string>();
        pending.Push(project);
        while (pending.TryPop(out var current))
        {
            foreach (var next in Diagram.GetValueOrDefault(current, []))
            {
                if (reachable.Add(next))
                {
                    pending.Push(next);
                }
            }
        }

        return reachable;
    }

    private static List<string> ReadProjectReferences(string project)
    {
        var assets = Path.Combine(Path.GetDirectoryName(project)!, "obj", "project.assets.json");
        using var document = JsonDocument.Parse(File.ReadAllText(assets));
        var frameworks = document.RootElement.GetProperty("project").GetProperty("restore").GetProperty("frameworks");

        var references = new List<string>();
        foreach (var framework in frameworks.EnumerateObject())
        {
            references.AddRange(
                framework.Value.GetProperty("projectReferences")
                    .EnumerateObject()
                    .Select(reference => Path.GetFileNameWithoutExtension(reference.Name)));
        }

        return references;
    }
}
