"""MVP 项目扫描器 - 分析本地项目工程并生成结构化文档."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any


class ProjectScanner:
    """扫描本地项目目录，提取关键信息并生成 MVP 项目文档."""

    # 项目描述文件优先级
    PROJECT_FILES = [
        "package.json",
        "pyproject.toml",
        "Cargo.toml",
        "go.mod",
        "pom.xml",
        "build.gradle",
        "Gemfile",
        "composer.json",
        "pubspec.yaml",
    ]

    # 忽略的目录
    IGNORE_DIRS = {
        "node_modules", ".git", "__pycache__", ".venv", "venv",
        "dist", "build", ".next", ".nuxt", "target", ".idea",
        ".vscode", ".cache", "coverage", ".tox", "eggs",
        ".eggs", "*.egg-info", ".mypy_cache", ".pytest_cache",
        ".codebuddy",
    }

    # 技术栈识别映射 — 文件名指标（用于文件存在性检测）
    TECH_FILE_INDICATORS: dict[str, list[str]] = {
        "Python": ["pyproject.toml", "setup.py", "requirements.txt", "Pipfile"],
        "JavaScript": ["package.json"],
        "TypeScript": ["tsconfig.json"],
        "Rust": ["Cargo.toml"],
        "Go": ["go.mod"],
        "Java": ["pom.xml", "build.gradle"],
        "Ruby": ["Gemfile"],
        "PHP": ["composer.json"],
        "Dart/Flutter": ["pubspec.yaml"],
        "微信小程序": ["app.json", "project.config.json"],
    }

    # 技术栈识别映射 — 依赖名指标（用于 package.json / requirements.txt 等）
    TECH_DEP_INDICATORS: dict[str, list[str]] = {
        "React": ["react", "next", "react-dom"],
        "Vue": ["vue", "nuxt"],
        "Angular": ["@angular/core"],
        "Svelte": ["svelte"],
        "Django": ["django"],
        "FastAPI": ["fastapi"],
        "Flask": ["flask"],
        "Express": ["express"],
        "NestJS": ["@nestjs"],
        "Gin": ["github.com/gin-gonic/gin"],
        "Spring": ["spring"],
        "Tailwind CSS": ["tailwindcss"],
        "Vite": ["vite"],
        "SQLite": ["sqlite3", "go-sqlite3", "gorm.io"],
        "Redis": ["redis", "go-redis", "ioredis"],
    }

    # README 章节标题的关键词映射
    README_SECTION_KEYWORDS: dict[str, list[str]] = {
        "features": ["功能", "features", "核心功能", "主要功能", "已上线功能", "产品功能"],
        "business": ["商业模式", "business model", "盈利", "收入", "定价", "订阅"],
        "marketing": ["营销", "冷启动", "获客", "增长", "推广", "marketing"],
        "tech": ["技术", "技术栈", "tech", "architecture", "架构"],
        "target_users": ["目标用户", "用户画像", "target user"],
        "milestones": ["里程碑", "迭代", "进展", "日志", "milestone", "roadmap", "路线图"],
        "data_model": ["数据模型", "数据库", "data model", "核心实体"],
    }

    def __init__(self, output_dir: str | Path | None = None):
        self.output_dir = Path(output_dir) if output_dir else None

    def scan(self, project_path: str | Path) -> dict[str, Any]:
        """扫描项目目录，返回结构化项目信息.

        支持递归扫描子目录检测技术栈，深度解析 README 中的
        功能表格、商业模式、营销策略、目标用户等结构化内容。

        Args:
            project_path: 项目根目录路径

        Returns:
            包含项目所有关键信息的字典
        """
        project_path = Path(project_path).resolve()
        if not project_path.is_dir():
            raise ValueError(f"目录不存在: {project_path}")

        project_name = project_path.name
        now = datetime.now()

        # 收集各类信息
        repo_url = self._detect_git_remote(project_path)
        tech_stack = self._detect_tech_stack(project_path)
        directory_tree = self._generate_tree(project_path, max_depth=3)
        readme_content = self._read_readme(project_path)
        project_meta = self._read_project_meta(project_path)
        one_liner = self._extract_description(project_meta, readme_content, project_name)
        features = self._extract_features(readme_content, project_meta)

        # 深度解析 README 中的结构化内容
        readme_sections = self._parse_readme_sections(readme_content)

        # 从 README 提取商业模式/营销/用户等信息
        target_users = readme_sections.get("target_users", "待补充")
        business_info = readme_sections.get("business", "")
        marketing_info = readme_sections.get("marketing", "")
        milestones_info = readme_sections.get("milestones", "")
        tech_info = readme_sections.get("tech", "")

        # 如果 README 中有技术架构描述，补充到 tech_stack
        if tech_info and not tech_stack:
            readme_techs = self._extract_tech_from_text(tech_info)
            for t in readme_techs:
                if t not in tech_stack:
                    tech_stack.append(t)

        return {
            "project_name": project_meta.get("name", project_name),
            "one_liner": one_liner,
            "repo_url": repo_url or "未配置",
            "local_path": str(project_path),
            "tech_stack": tech_stack,
            "tech_stack_display": ", ".join(tech_stack) if tech_stack else "未识别",
            "status": "开发中",
            "created_date": now.strftime("%Y-%m-%d"),
            "updated_date": now.strftime("%Y-%m-%d"),
            "directory_tree": directory_tree,
            "features": features,
            "features_table": self._format_features_table(features),
            # 从 README 深度解析的字段
            "target_users": target_users if target_users else "待补充",
            "value_proposition": self._extract_value_proposition(readme_content) or "待补充",
            "revenue_model": self._extract_revenue_model(business_info) or "待补充",
            "acquisition_channels": self._extract_section_content(marketing_info, "渠道") or "待补充",
            "content_strategy": self._extract_section_content(marketing_info, "内容") or "待补充",
            "growth_strategy": self._extract_section_content(marketing_info, "增长") or "待补充",
            "users_count": "-",
            "dau_mau": "-",
            "traffic": "-",
            "revenue": "-",
            "milestones_table": self._format_milestones(milestones_info, now),
            "todo_list": "- [ ] 补充商业模式\n- [ ] 补充营销策略\n- [ ] 记录运营数据",
        }

    def generate_doc(
        self,
        project_path: str | Path,
        output_dir: str | Path | None = None,
    ) -> tuple[str, str]:
        """扫描项目并生成 Markdown 文档.

        Args:
            project_path: 项目根目录路径
            output_dir: 输出目录（可选）

        Returns:
            (文档内容, 保存路径)
        """
        data = self.scan(project_path)
        content = self._render(data)

        save_dir = Path(output_dir) if output_dir else self.output_dir
        if save_dir:
            save_dir.mkdir(parents=True, exist_ok=True)
            safe_name = re.sub(r'[^\w\u4e00-\u9fff-]', '_', data["project_name"])
            filename = f"{safe_name}_{data['created_date'].replace('-', '')}.md"
            filepath = save_dir / filename
            filepath.write_text(content, encoding="utf-8")
            return content, str(filepath)

        return content, ""

    def _detect_git_remote(self, project_path: Path) -> str:
        """从 .git/config 提取远程仓库 URL."""
        git_config = project_path / ".git" / "config"
        if not git_config.exists():
            # 尝试 git 命令
            try:
                result = subprocess.run(
                    ["git", "remote", "get-url", "origin"],
                    cwd=str(project_path),
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if result.returncode == 0:
                    return result.stdout.strip()
            except (subprocess.TimeoutExpired, FileNotFoundError):
                pass
            return ""

        try:
            content = git_config.read_text(encoding="utf-8")
            # 匹配 [remote "origin"] 下的 url
            match = re.search(r'\[remote "origin"\][^\[]*url\s*=\s*(.+)', content)
            if match:
                return match.group(1).strip()
        except Exception:
            pass
        return ""

    def _detect_tech_stack(self, project_path: Path) -> list[str]:
        """递归识别项目技术栈（扫描根目录 + 子目录）."""
        detected: list[str] = []

        # 收集根目录 + 一级子目录 + 二级子目录中的所有文件和依赖信息
        dirs_to_scan = [project_path]
        for child in project_path.iterdir():
            if child.is_dir() and child.name not in self.IGNORE_DIRS and not child.name.startswith("."):
                dirs_to_scan.append(child)
                # 二级子目录
                try:
                    for grandchild in child.iterdir():
                        if grandchild.is_dir() and grandchild.name not in self.IGNORE_DIRS and not grandchild.name.startswith("."):
                            dirs_to_scan.append(grandchild)
                except PermissionError:
                    pass

        # 在所有目录中检测文件指标
        for scan_dir in dirs_to_scan:
            try:
                existing_files = {f.name for f in scan_dir.iterdir() if f.is_file()}
            except PermissionError:
                continue

            for tech, indicators in self.TECH_FILE_INDICATORS.items():
                if tech in detected:
                    continue
                for indicator in indicators:
                    if indicator in existing_files:
                        detected.append(tech)
                        break

            # 深度检测：读取 package.json 中的依赖
            pkg_json = scan_dir / "package.json"
            if pkg_json.exists():
                self._detect_from_package_json(pkg_json, detected)

            # 读取 go.mod 中的依赖
            go_mod = scan_dir / "go.mod"
            if go_mod.exists():
                self._detect_from_text_file(go_mod, detected)

            # 读取 pyproject.toml / requirements.txt 中的依赖
            for dep_file in ["pyproject.toml", "requirements.txt"]:
                dep_path = scan_dir / dep_file
                if dep_path.exists():
                    self._detect_from_text_file(dep_path, detected)

        return detected

    def _detect_from_package_json(self, pkg_json: Path, detected: list[str]) -> None:
        """从 package.json 识别依赖中的技术栈."""
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
            all_deps = {
                **pkg.get("dependencies", {}),
                **pkg.get("devDependencies", {}),
            }
            for tech, indicators in self.TECH_DEP_INDICATORS.items():
                if tech in detected:
                    continue
                for indicator in indicators:
                    if any(indicator in dep for dep in all_deps):
                        detected.append(tech)
                        break
        except (json.JSONDecodeError, Exception):
            pass

    def _detect_from_text_file(self, filepath: Path, detected: list[str]) -> None:
        """从文本依赖文件（go.mod/pyproject.toml/requirements.txt）识别技术栈."""
        try:
            content = filepath.read_text(encoding="utf-8").lower()
            for tech, indicators in self.TECH_DEP_INDICATORS.items():
                if tech in detected:
                    continue
                for indicator in indicators:
                    if indicator.lower() in content:
                        detected.append(tech)
                        break
        except Exception:
            pass

    def _generate_tree(self, project_path: Path, max_depth: int = 3) -> str:
        """生成目录树字符串."""
        lines = [project_path.name + "/"]
        self._tree_walk(project_path, lines, prefix="", depth=0, max_depth=max_depth)
        return "\n".join(lines[:60])  # 限制行数

    def _tree_walk(
        self,
        path: Path,
        lines: list[str],
        prefix: str,
        depth: int,
        max_depth: int,
    ) -> None:
        if depth >= max_depth or len(lines) >= 60:
            return

        try:
            entries = sorted(
                path.iterdir(),
                key=lambda e: (not e.is_dir(), e.name.lower()),
            )
        except PermissionError:
            return

        # 过滤忽略目录和隐藏文件
        entries = [
            e for e in entries
            if e.name not in self.IGNORE_DIRS
            and not e.name.startswith(".")
        ]

        for i, entry in enumerate(entries):
            if len(lines) >= 60:
                lines.append(f"{prefix}└── ... (更多文件省略)")
                return

            is_last = i == len(entries) - 1
            connector = "└── " if is_last else "├── "
            lines.append(f"{prefix}{connector}{entry.name}{'/' if entry.is_dir() else ''}")

            if entry.is_dir():
                extension = "    " if is_last else "│   "
                self._tree_walk(entry, lines, prefix + extension, depth + 1, max_depth)

    def _read_readme(self, project_path: Path) -> str:
        """读取 README 文件（加大读取上限以支持深度解析）."""
        for name in ["README.md", "readme.md", "README.MD", "README"]:
            readme = project_path / name
            if readme.exists():
                try:
                    return readme.read_text(encoding="utf-8")[:20000]
                except Exception:
                    pass
        return ""

    def _read_project_meta(self, project_path: Path) -> dict[str, Any]:
        """从项目配置文件读取元数据."""
        meta: dict[str, Any] = {}

        # package.json
        pkg_json = project_path / "package.json"
        if pkg_json.exists():
            try:
                pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
                meta["name"] = pkg.get("name", "")
                meta["description"] = pkg.get("description", "")
                meta["version"] = pkg.get("version", "")
                meta["scripts"] = list(pkg.get("scripts", {}).keys())
                return meta
            except Exception:
                pass

        # pyproject.toml (简单解析)
        pyproject = project_path / "pyproject.toml"
        if pyproject.exists():
            try:
                content = pyproject.read_text(encoding="utf-8")
                name_match = re.search(r'name\s*=\s*"([^"]+)"', content)
                desc_match = re.search(r'description\s*=\s*"([^"]+)"', content)
                if name_match:
                    meta["name"] = name_match.group(1)
                if desc_match:
                    meta["description"] = desc_match.group(1)
                return meta
            except Exception:
                pass

        # Cargo.toml
        cargo = project_path / "Cargo.toml"
        if cargo.exists():
            try:
                content = cargo.read_text(encoding="utf-8")
                name_match = re.search(r'name\s*=\s*"([^"]+)"', content)
                desc_match = re.search(r'description\s*=\s*"([^"]+)"', content)
                if name_match:
                    meta["name"] = name_match.group(1)
                if desc_match:
                    meta["description"] = desc_match.group(1)
                return meta
            except Exception:
                pass

        return meta

    def _extract_description(
        self,
        meta: dict[str, Any],
        readme: str,
        fallback: str,
    ) -> str:
        """提取项目一句话描述."""
        # 优先从 meta 中取
        if meta.get("description"):
            return meta["description"]

        if readme:
            lines = readme.strip().split("\n")

            # 1. 优先提取 # 标题行中 "—" 或 "-" 后的副标题
            for line in lines:
                line = line.strip()
                if line.startswith("#"):
                    # 匹配 "# 项目名 — 一句话描述" 或 "# 项目名 - 一句话描述"
                    match = re.match(r'^#+\s+.+?[\-—]\s*(.+)', line)
                    if match:
                        desc = match.group(1).strip()
                        if len(desc) > 5:
                            return desc[:200]

            # 2. 查找引用格式的定位语（> "xxx"）
            for line in lines:
                line = line.strip()
                if line.startswith(">"):
                    content = line.lstrip(">").strip().strip('"').strip('"').strip('"')
                    # 跳过纯日期/时间等元信息
                    if re.match(r'^(项目启动|启动时间|创建时间|更新时间|时间|日期)', content):
                        continue
                    if len(content) > 8:
                        return content[:200]

            # 3. 查找 "### 解决方案" 或 "### 一句话定位" 下的内容
            in_desc_section = False
            for line in lines:
                stripped = line.strip()
                if re.match(r'^#{1,4}\s*(解决方案|一句话定位|项目定位|核心定位)', stripped):
                    in_desc_section = True
                    continue
                if in_desc_section:
                    if re.match(r'^#{1,4}\s', stripped):
                        break
                    text = stripped.lstrip(">").strip().strip("*")
                    if text and len(text) > 5 and not text.startswith("|"):
                        return text[:200]

            # 4. Fallback: 第一行有意义的普通文字
            for line in lines:
                line = line.strip()
                if line.startswith("#") or not line:
                    continue
                if line.startswith("![") or line.startswith("[![") or line.startswith(">"):
                    continue
                if line.startswith("|") or line.startswith("---"):
                    continue
                if len(line) > 5:
                    return line[:200]

        return f"{fallback} - MVP 项目"

    def _extract_features(
        self,
        readme: str,
        meta: dict[str, Any],
    ) -> list[dict[str, str]]:
        """从 README 中提取功能列表（支持列表项和表格行）."""
        features: list[dict[str, str]] = []

        if not readme:
            # 从 scripts 推断
            scripts = meta.get("scripts", [])
            common_features = {
                "dev": ("本地开发", "已实现"),
                "build": ("构建打包", "已实现"),
                "test": ("测试", "已实现"),
                "lint": ("代码检查", "已实现"),
                "deploy": ("部署", "已实现"),
                "start": ("启动服务", "已实现"),
            }
            for script in scripts:
                if script in common_features:
                    name, status = common_features[script]
                    features.append({"name": name, "status": status, "desc": ""})
            return features

        # 查找功能相关章节
        in_features = False
        in_table = False
        table_col_indices: dict[str, int] = {}

        for line in readme.split("\n"):
            stripped = line.strip()

            # 检测功能章节标题
            if re.match(r'^#{1,3}\s*(features|功能|核心功能|主要功能|已上线功能|产品功能)', stripped, re.I):
                in_features = True
                in_table = False
                continue

            # 遇到同级或更高级标题则退出
            if in_features and re.match(r'^#{1,3}\s', stripped) and not re.match(
                r'^#{4,}\s', stripped
            ):
                # 允许子标题（####）继续
                if not re.match(r'^#{1,3}\s*(features|功能|核心功能|已上线|用户端|管理|后端|API)', stripped, re.I):
                    break

            if not in_features:
                continue

            # 检测表格头（包含功能/模块相关关键词）
            if "|" in stripped and re.search(r'功能|模块|能力|Feature|页面', stripped, re.I):
                cols = [c.strip() for c in stripped.split("|")]
                cols = [c for c in cols if c]  # 去除空列
                for i, col in enumerate(cols):
                    col_lower = col.lower()
                    if any(k in col_lower for k in ["功能", "模块", "能力", "feature"]):
                        table_col_indices["name"] = i
                    elif any(k in col_lower for k in ["状态", "status"]):
                        table_col_indices["status"] = i
                    elif any(k in col_lower for k in ["说明", "描述", "desc", "具体功能"]):
                        table_col_indices["desc"] = i
                in_table = bool(table_col_indices.get("name") is not None)
                continue

            # 跳过表格分隔行
            if in_table and re.match(r'^\|[\s\-:|]+\|$', stripped):
                continue

            # 解析表格数据行
            if in_table and "|" in stripped:
                cols = [c.strip() for c in stripped.split("|")]
                cols = [c for c in cols if c]
                if cols:
                    name_idx = table_col_indices.get("name", 0)
                    status_idx = table_col_indices.get("status")
                    desc_idx = table_col_indices.get("desc")

                    name = cols[name_idx] if name_idx < len(cols) else ""
                    # 清理 markdown 格式
                    name = re.sub(r'[*_`\[\]]', '', name).strip()
                    if not name or name.startswith("---"):
                        continue

                    status = ""
                    if status_idx is not None and status_idx < len(cols):
                        status = cols[status_idx].strip()
                    desc = ""
                    if desc_idx is not None and desc_idx < len(cols):
                        desc = re.sub(r'[*_`]', '', cols[desc_idx]).strip()

                    features.append({
                        "name": name[:80],
                        "status": status or "已实现",
                        "desc": desc[:100],
                    })
                continue

            # 提取列表项
            if re.match(r'^[-*]\s', stripped):
                feature_text = re.sub(r'^[-*]\s+', '', stripped)
                feature_text = re.sub(r'[*_`\[\]]', '', feature_text)
                if feature_text and len(feature_text) > 2:
                    # 检测状态标记
                    status = "已实现"
                    if any(k in feature_text for k in ["✅", "已完成", "已上线"]):
                        status = "✅ 已上线"
                    elif any(k in feature_text for k in ["❌", "未实现", "计划中"]):
                        status = "计划中"
                    elif "⚠️" in feature_text:
                        status = "进行中"
                    features.append({
                        "name": feature_text[:80],
                        "status": status,
                        "desc": "",
                    })

        return features[:20]

    def _format_features_table(self, features: list[dict[str, str]]) -> str:
        """格式化功能列表为 Markdown 表格行."""
        if not features:
            return "| 待补充 | - | - |"
        lines = []
        for f in features:
            lines.append(f"| {f['name']} | {f['status']} | {f.get('desc', '')} |")
        return "\n".join(lines)

    # ========== README 深度解析方法 ==========

    def _parse_readme_sections(self, readme: str) -> dict[str, str]:
        """将 README 按章节拆分，匹配关键词归类.

        Returns:
            {section_type: section_content} 映射
        """
        if not readme:
            return {}

        sections: dict[str, str] = {}
        current_type: str | None = None
        current_lines: list[str] = []

        for line in readme.split("\n"):
            # 检测标题行
            header_match = re.match(r'^(#{1,3})\s+(.+)', line)
            if header_match:
                # 保存上一个 section
                if current_type and current_lines:
                    content = "\n".join(current_lines).strip()
                    if current_type in sections:
                        sections[current_type] += "\n\n" + content
                    else:
                        sections[current_type] = content

                # 识别新 section 类型
                title = header_match.group(2).strip().lower()
                # 去除序号前缀如 "一、" "二、" "1." 等
                title = re.sub(r'^[一二三四五六七八九十\d]+[、.．]\s*', '', title)
                current_type = self._classify_section(title)
                current_lines = []
            elif current_type:
                current_lines.append(line)

        # 保存最后一个 section
        if current_type and current_lines:
            content = "\n".join(current_lines).strip()
            if current_type in sections:
                sections[current_type] += "\n\n" + content
            else:
                sections[current_type] = content

        return sections

    def _classify_section(self, title: str) -> str | None:
        """根据标题文本归类到 section 类型."""
        for section_type, keywords in self.README_SECTION_KEYWORDS.items():
            for kw in keywords:
                if kw.lower() in title:
                    return section_type
        return None

    def _extract_value_proposition(self, readme: str) -> str:
        """从 README 中提取价值主张/核心问题/解决方案."""
        if not readme:
            return ""

        results = []
        # 查找 "核心问题" "解决方案" "定位" 相关段落
        patterns = [
            r'(?:核心问题|解决方案|一句话定位)\s*\n(.*?)(?=\n#{1,3}\s|\n---|\Z)',
            r'>\s*"([^"]+)"',  # 引用格式的定位语
        ]
        for pattern in patterns:
            matches = re.findall(pattern, readme, re.DOTALL)
            for match in matches:
                text = match.strip()
                if text and len(text) > 5 and len(text) < 500:
                    results.append(text)

        if results:
            return results[0]
        return ""

    def _extract_revenue_model(self, business_section: str) -> str:
        """从商业模式章节提取盈利方式."""
        if not business_section:
            return ""

        # 提取表格内容（订阅方案等）
        tables = self._extract_tables_from_section(business_section)
        if tables:
            return "\n".join(tables)

        # 提取代码块中的流程图
        code_blocks = re.findall(r'```[^\n]*\n(.*?)```', business_section, re.DOTALL)
        if code_blocks:
            return code_blocks[0].strip()[:500]

        # 返回前 500 字符
        return business_section[:500].strip()

    def _extract_section_content(self, section: str, keyword: str) -> str:
        """从章节内容中提取与关键词相关的子段落."""
        if not section:
            return ""

        # 查找包含关键词的子标题下的内容
        lines = section.split("\n")
        in_target = False
        result_lines: list[str] = []

        for line in lines:
            stripped = line.strip()
            if re.match(r'^#{1,4}\s', stripped) or re.match(r'^\*\*[^*]+\*\*', stripped):
                if keyword in stripped:
                    in_target = True
                    continue
                elif in_target:
                    break
            if in_target:
                result_lines.append(line)

        if result_lines:
            return "\n".join(result_lines).strip()[:500]

        # 如果没找到子标题，返回整个 section 的概要
        return section[:500].strip() if len(section) > 10 else ""

    def _extract_tables_from_section(self, section: str) -> list[str]:
        """从章节中提取完整的 Markdown 表格."""
        tables = []
        current_table: list[str] = []
        in_table = False

        for line in section.split("\n"):
            stripped = line.strip()
            if "|" in stripped and not stripped.startswith("```"):
                current_table.append(stripped)
                in_table = True
            elif in_table:
                if current_table:
                    tables.append("\n".join(current_table))
                    current_table = []
                in_table = False

        if current_table:
            tables.append("\n".join(current_table))

        return tables

    def _extract_tech_from_text(self, tech_text: str) -> list[str]:
        """从技术架构描述文本中提取技术栈关键词."""
        known_techs = [
            "React", "Vue", "Angular", "Svelte", "TypeScript", "JavaScript",
            "Python", "Go", "Rust", "Java", "Ruby", "PHP",
            "Django", "FastAPI", "Flask", "Express", "Gin", "Spring",
            "SQLite", "MySQL", "PostgreSQL", "MongoDB", "Redis",
            "Docker", "Nginx", "Tailwind", "Vite", "Webpack",
            "微信小程序", "UniApp",
        ]
        detected = []
        text_lower = tech_text.lower()
        for tech in known_techs:
            if tech.lower() in text_lower and tech not in detected:
                detected.append(tech)
        return detected

    def _format_milestones(self, milestones_section: str, now: datetime) -> str:
        """格式化里程碑为表格行（只提取包含日期的行）."""
        if not milestones_section:
            return f"| {now.strftime('%Y-%m-%d')} | 项目文档创建 |"

        lines = []
        for line in milestones_section.split("\n"):
            stripped = line.strip()
            if "|" in stripped and not re.match(r'^\|[\s\-:|]+\|$', stripped):
                # 跳过表头
                if re.search(r'日期|事件|进展|Date|指标|维度|维度', stripped, re.I):
                    continue
                cols = [c.strip() for c in stripped.split("|")]
                cols = [c for c in cols if c]
                if len(cols) >= 2:
                    # 只保留第一列包含日期格式的行（YYYY-MM-DD 或 YYYY-MM）
                    if re.search(r'\d{4}-\d{2}', cols[0]):
                        lines.append(f"| {cols[0]} | {cols[1]} |")

        if lines:
            return "\n".join(lines)
        return f"| {now.strftime('%Y-%m-%d')} | 项目文档创建 |"

    def _render(self, data: dict[str, Any]) -> str:
        """渲染 Markdown 模板."""
        # 尝试加载 Jinja2 模板
        template_path = (
            Path(__file__).parent.parent / "templates" / "project-template.md"
        )

        if template_path.exists():
            try:
                from jinja2 import Template
                template_content = template_path.read_text(encoding="utf-8")
                template = Template(template_content)
                return template.render(**data)
            except ImportError:
                pass

        # Fallback: 简单字符串替换
        if template_path.exists():
            content = template_path.read_text(encoding="utf-8")
            for key, value in data.items():
                placeholder = "{{" + key + "}}"
                if isinstance(value, list):
                    value = ", ".join(str(v) for v in value)
                content = content.replace(placeholder, str(value))
            return content

        # 最终 fallback: 直接构建
        return self._build_markdown(data)

    def _build_markdown(self, data: dict[str, Any]) -> str:
        """直接构建 Markdown 文档."""
        tech_display = data.get("tech_stack_display", "")
        return f"""---
title: "{data['project_name']}"
type: project
created: "{data['created_date']}"
updated: "{data['updated_date']}"
repo: "{data['repo_url']}"
local_path: "{data['local_path']}"
tech_stack: [{tech_display}]
status: "{data['status']}"
---

# {data['project_name']}

> {data['one_liner']}

---

## 基本信息

| 字段 | 内容 |
|------|------|
| 项目名称 | {data['project_name']} |
| 一句话介绍 | {data['one_liner']} |
| 代码仓库 | {data['repo_url']} |
| 本地路径 | `{data['local_path']}` |
| 技术栈 | {tech_display} |
| 当前状态 | {data['status']} |
| 创建日期 | {data['created_date']} |

---

## 项目结构

```
{data['directory_tree']}
```

---

## 核心功能

| 功能 | 状态 | 说明 |
|------|------|------|
{data['features_table']}

---

## 商业模式

### 目标用户
{data['target_users']}

### 价值主张
{data['value_proposition']}

### 盈利方式
{data['revenue_model']}

---

## 营销模式

### 获客渠道
{data['acquisition_channels']}

### 内容策略
{data['content_strategy']}

### 增长策略
{data['growth_strategy']}

---

## 运营数据

| 指标 | 数值 | 更新日期 |
|------|------|----------|
| 用户量 | {data['users_count']} | {data['updated_date']} |
| 日活 / 月活 | {data['dau_mau']} | {data['updated_date']} |
| 流量 (PV/UV) | {data['traffic']} | {data['updated_date']} |
| 营收 | {data['revenue']} | {data['updated_date']} |

---

## 里程碑

| 日期 | 事件 |
|------|------|
{data['milestones_table']}

---

## 待办 & 规划

{data['todo_list']}

---

*文档由 mvp-project Skill 自动生成*
*更新时间: {data['updated_date']}*
"""
