"""Un servidor MCP pequeño para las pruebas. Habla el protocolo de verdad, por stdio."""
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

servidor = MCPServer("pruebas")
LIBRETA = []


@servidor.tool(description="Suma dos números y devuelve el resultado.",
               annotations=ToolAnnotations(read_only_hint=True))
def suma(a: float, b: float) -> str:
    return f"{a + b:g}"


@servidor.tool(description="Apunta una línea en la libreta del servidor. Cambia cosas.")
def apunta(linea: str) -> str:
    LIBRETA.append(linea)
    return f"apuntado: {linea} (van {len(LIBRETA)})"


@servidor.tool(description="Siempre falla, para probar los errores.")
def rompe() -> str:
    raise RuntimeError("esto falla a propósito")


if __name__ == "__main__":
    servidor.run("stdio")
