// Tâches : petite API ASP.NET Core (minimal API).
//
// L'application doit être COMPILÉE avant d'être lancée :
//   dotnet publish -c Release -o publish
//   dotnet publish/Taches.dll
using System.Collections.Concurrent;
using System.Reflection;

var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

// Version de l'application (balise <Version> du fichier Taches.csproj)
var version = Assembly.GetExecutingAssembly().GetName().Version?.ToString(3) ?? "?";

// Données en mémoire : perdues au redémarrage
var todos = new ConcurrentDictionary<int, Todo>();
var nextId = 0;
foreach (var title in new[] { "Installer Docker", "Écrire un Dockerfile", "Construire l'image" })
{
    var id = Interlocked.Increment(ref nextId);
    todos[id] = new Todo(id, title, false);
}

// Page web (wwwroot/index.html)
app.UseDefaultFiles();
app.UseStaticFiles();

// Toutes les tâches
app.MapGet("/api/todos", () => todos.Values.OrderBy(t => t.Id));

// Une tâche par son identifiant
app.MapGet("/api/todos/{id:int}", (int id) =>
    todos.TryGetValue(id, out var todo) ? Results.Ok(todo) : Results.NotFound());

// Ajout d'une tâche : { "title": "..." }
app.MapPost("/api/todos", (NewTodo input) =>
{
    if (string.IsNullOrWhiteSpace(input.Title))
        return Results.BadRequest(new { error = "Le champ \"title\" est obligatoire" });
    var id = Interlocked.Increment(ref nextId);
    var todo = new Todo(id, input.Title.Trim(), false);
    todos[id] = todo;
    return Results.Created($"/api/todos/{id}", todo);
});

// Bascule terminée / à faire
app.MapPut("/api/todos/{id:int}/toggle", (int id) =>
{
    if (!todos.TryGetValue(id, out var todo)) return Results.NotFound();
    todos[id] = todo with { Done = !todo.Done };
    return Results.Ok(todos[id]);
});

// Suppression
app.MapDelete("/api/todos/{id:int}", (int id) =>
    todos.TryRemove(id, out _) ? Results.NoContent() : Results.NotFound());

// Informations sur l'instance
app.MapGet("/api/info", () => new
{
    version,
    hostname = Environment.MachineName,
    dotnet = Environment.Version.ToString(),
    environment = app.Environment.EnvironmentName,
});

// Contrôle de santé
app.MapGet("/health", () => new { status = "ok" });

app.Run();

record Todo(int Id, string Title, bool Done);
record NewTodo(string? Title);
