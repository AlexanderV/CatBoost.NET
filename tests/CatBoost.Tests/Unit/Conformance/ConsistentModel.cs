using System.Text.Json.Nodes;

namespace CatBoost.Tests.Unit.Conformance;

/// <summary>
/// Changes one split of a model.json in a temporary copy of the results and makes the fields that the
/// reference derives from the used splits follow it: every list of borders of <c>features_info</c> (float
/// features first, then CTRs) holds exactly the sorted distinct borders that some split uses, and
/// <c>split_index</c> numbers them across all lists. The fixtures of the reference have this shape, which the
/// tests of the divergence order rely on; the helper only builds the input of a comparison.
/// </summary>
internal static class ConsistentModel
{
    /// <summary>
    /// Sets the border of a split of a tree and, when <paramref name="feature"/> is given, its float feature;
    /// otherwise the border stays in the list of the old one.
    /// </summary>
    public static void ChangeSplit(JsonObject model, int tree, int split, int? feature, double border)
    {
        var lists = Lists(model);
        var offsets = Offsets(lists);
        var entries = new List<(JsonObject Split, int List, double Value)>();
        foreach (var treeNode in model["oblivious_trees"]!.AsArray())
        {
            foreach (var node in treeNode!["splits"]!.AsArray())
            {
                var splitNode = node!.AsObject();
                var index = (int)splitNode["split_index"]!;
                var list = Array.FindLastIndex(offsets, offset => offset <= index);
                entries.Add((splitNode, list, (double)lists[list][index - offsets[list]]!));
            }
        }

        var changed = model["oblivious_trees"]![tree]!["splits"]![split]!.AsObject();
        var position = entries.FindIndex(entry => ReferenceEquals(entry.Split, changed));
        var target = feature ?? entries[position].List;
        if (feature is not null)
        {
            changed["float_feature_index"] = feature.Value;
        }

        changed["border"] = border;
        entries[position] = (changed, target, border);

        for (var list = 0; list < lists.Length; list++)
        {
            var values = entries.Where(entry => entry.List == list).Select(entry => entry.Value).Distinct().Order().ToArray();
            lists[list].Clear();
            foreach (var value in values)
            {
                lists[list].Add(value);
            }
        }

        offsets = Offsets(lists);
        foreach (var (splitNode, list, value) in entries)
        {
            var values = lists[list].Select(node => (double)node!).ToList();
            splitNode["split_index"] = offsets[list] + values.IndexOf(value);
        }
    }

    private static JsonArray[] Lists(JsonObject model)
    {
        var info = model["features_info"]!;
        IEnumerable<JsonNode?> floats = info["float_features"]!.AsArray();
        IEnumerable<JsonNode?> ctrs = info["ctrs"] is JsonArray array ? array : [];
        return [.. floats.Concat(ctrs).Select(node => node!["borders"]!.AsArray())];
    }

    private static int[] Offsets(JsonArray[] lists)
    {
        var offsets = new int[lists.Length];
        for (var list = 1; list < lists.Length; list++)
        {
            offsets[list] = offsets[list - 1] + lists[list - 1].Count;
        }

        return offsets;
    }
}
