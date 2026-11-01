# Como as versões do projeto foram fixadas com mise

Esta nota pode ser copiada para o Obsidian. O projeto usa Java, Python e Gradle; suas versões estão em [`mise.toml`](../mise.toml): Temurin `21.0.13+9.0.LTS`, Python `3.14.10` e Gradle `9.7.1`.

## Passos usados

1. Declarei as três ferramentas em `[tools]` no `mise.toml`. A versão completa de cada uma impede que uma atualização automática troque o ambiente do projeto.
2. Ativei `lockfile = true` em `[settings]`. O [`mise.lock`](../mise.lock) guarda URLs e checksums dos artefatos disponíveis para cada plataforma. Ele deve ser versionado junto com o `mise.toml`.
3. Configurei `_.python.venv = { path = ".venv", create = true }` em `[env]` para criar o ambiente Python local. A pasta `.venv/` está no `.gitignore`.
4. Mantive o [Gradle Wrapper](../java-collector/gradle/wrapper/gradle-wrapper.properties) na mesma versão `9.7.1`, para que o projeto Java também indique explicitamente sua versão de Gradle.

Na raiz do projeto, a instalação e a conferência são:

```bash
mise install --locked java python gradle
mise exec -- java -version
mise exec -- python --version
mise exec -- gradle --version
mise exec -- python -m pip install -e './python-analyzer[dev]'
```

Depois, execute comandos do projeto com `mise exec --`, por exemplo:

```bash
mise exec -- gradle -p java-collector test
cd python-analyzer
mise exec -- python -m pytest
```

Ao atualizar uma ferramenta, altere sua versão em `mise.toml`, gere novamente o lockfile com `mise lock` e registre os dois arquivos no mesmo commit. Também atualize a versão do Gradle Wrapper se mudar o Gradle.
