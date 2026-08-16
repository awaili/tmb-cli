from setuptools import setup, find_packages

setup(
    name="tmb",
    version="0.1.0",
    description="Migrate application code and SQL/stored procedures onto Tencent Cloud (LLM-driven; Tencent Cloud TokenHub or any OpenAI-compatible gateway).",
    packages=find_packages(include=["tmb", "tmb.*"]),
    scripts=["bin/tmb"],
    python_requires=">=3.8",
    install_requires=[],  # stdlib only
    entry_points={"console_scripts": ["tmb=tmb.cli:main"]},
)