namespace CatBoost.Conformance;

/// <summary>The entry point of the conformance command.</summary>
internal static class Program
{
    private static int Main(string[] args)
    {
        var directory = new DirectoryInfo(Directory.GetCurrentDirectory());
        while (directory is not null && !File.Exists(Path.Combine(directory.FullName, "CatBoost.sln")))
        {
            directory = directory.Parent;
        }

        if (directory is null)
        {
            Console.Error.WriteLine("error: CatBoost.sln was not found in the current directory or above it");
            return 2;
        }

        return ConformanceCommand.Run(args, directory.FullName, Console.Out, Console.Error);
    }
}
