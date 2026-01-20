"""
Skill 命令测试脚本
用于测试 skill 加载和使用的情况
"""
import os
import sys
from pathlib import Path

# 添加 src 目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.skill_loader import SkillLoader
from src.config import config


def test_skill_loader():
    """测试 SkillLoader 加载 skill 文件"""
    print("=" * 60)
    print("测试 1: SkillLoader 加载")
    print("=" * 60)
    
    loader = SkillLoader()
    skills = loader.load_all()
    
    print(f"\n加载的 skill 数量: {len(skills)}")
    
    if skills:
        print("\n已加载的 skills:")
        for name, skill in skills.items():
            print(f"  - 名称: {name}")
            print(f"    描述: {skill.description}")
            print(f"    文件: {skill.file_path}")
            print(f"    内容长度: {len(skill.content)} 字符")
            print()
    else:
        print("\n⚠️ 没有找到任何 skill!")
        print("提示: skill 文件需要包含 YAML frontmatter，例如:")
        print("""
---
name: 发票
description: 发票开具相关的问题解答
---
（skill 内容...）
""")


def test_skill_tool_definition():
    """测试 Skill 工具定义生成"""
    print("\n" + "=" * 60)
    print("测试 2: Skill 工具定义生成")
    print("=" * 60)
    
    loader = SkillLoader()
    tool_def = loader.build_skill_tool_definition()
    
    print("\n生成的工具定义:")
    print(f"  工具类型: {tool_def['type']}")
    print(f"  工具名称: {tool_def['function']['name']}")
    print(f"\n描述内容:\n{tool_def['function']['description']}")


def test_get_skill():
    """测试获取单个 skill"""
    print("\n" + "=" * 60)
    print("测试 3: 获取单个 skill")
    print("=" * 60)
    
    loader = SkillLoader()
    
    # TODO: 用户补充 - 在这里输入要测试的 skill 名称
    skill_name = input("\n请输入要测试的 skill 名称 (留空跳过): ").strip()
    
    if skill_name:
        skill = loader.get_skill(skill_name)
        if skill:
            print(f"\n✅ 找到 skill: {skill.name}")
            print(f"描述: {skill.description}")
            print(f"\n内容预览 (前500字符):")
            print("-" * 40)
            print(skill.content[:500])
            print("-" * 40)
        else:
            print(f"\n❌ 未找到 skill: {skill_name}")
    else:
        print("跳过单个 skill 测试")


def test_skill_file_format():
    """测试 skill 文件格式"""
    print("\n" + "=" * 60)
    print("测试 4: 检查 skill 文件格式")
    print("=" * 60)
    
    skills_dir = Path(config.SKILLS_DIR)
    print(f"\nSkills 目录: {skills_dir}")
    
    if not skills_dir.exists():
        print("❌ Skills 目录不存在!")
        return
    
    md_files = list(skills_dir.glob("*.md"))
    print(f"找到 {len(md_files)} 个 .md 文件\n")
    
    import frontmatter
    
    for md_file in md_files:
        print(f"检查: {md_file.name}")
        try:
            with open(md_file, "r", encoding="utf-8") as f:
                post = frontmatter.load(f)
            
            name = post.metadata.get("name")
            description = post.metadata.get("description")
            
            if name and description:
                print(f"  ✅ 格式正确 - name: {name}")
            else:
                missing = []
                if not name:
                    missing.append("name")
                if not description:
                    missing.append("description")
                print(f"  ⚠️ 缺少字段: {', '.join(missing)}")
        except Exception as e:
            print(f"  ❌ 解析失败: {e}")
        print()


def interactive_test():
    """交互式测试 - 待用户补充"""
    print("\n" + "=" * 60)
    print("测试 5: 交互式测试")
    print("=" * 60)
    
    # TODO: 用户补充 - 在这里添加自定义的测试逻辑
    # 例如：
    # - 测试特定的 skill 内容匹配
    # - 测试 API 调用
    # - 测试策略应用
    
    print("\n此测试待用户补充实现...")
    print("你可以在这里添加自定义的测试逻辑")
    
    # 示例: 用户输入测试
    user_input = input("\n请输入测试内容 (留空跳过): ").strip()
    if user_input:
        print(f"\n你输入的内容: {user_input}")
        # TODO: 在这里添加基于用户输入的测试逻辑


def main():
    """主测试函数"""
    print("\n" + "🔧 Skill 命令测试脚本 🔧".center(60))
    print("=" * 60)
    print(f"配置信息:")
    print(f"  Skills 目录: {config.SKILLS_DIR}")
    print(f"  策略: {config.SKILL_STRATEGY}")
    
    # 运行测试
    test_skill_loader()
    test_skill_tool_definition()
    test_skill_file_format()
    test_get_skill()
    interactive_test()
    
    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
