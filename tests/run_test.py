"""
Skill 命令测试脚本 (非交互式版本)
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, '.')

from src.skill_loader import SkillLoader
from src.config import config


def main():
    print("\n" + "=" * 60)
    print("🔧 Skill 命令测试脚本 🔧".center(50))
    print("=" * 60)
    
    # 测试 1: 加载 skills
    print("\n📋 测试 1: SkillLoader 加载")
    print("-" * 40)
    
    loader = SkillLoader()
    skills = loader.load_all()
    
    print(f"✅ 加载了 {len(skills)} 个 skill:")
    for name, skill in skills.items():
        print(f"   - {name}: {skill.description}")
        print(f"     文件: {skill.file_path}")
        print(f"     内容长度: {len(skill.content)} 字符")
    
    # 测试 2: 工具定义
    print("\n📋 测试 2: Skill 工具定义")
    print("-" * 40)
    
    tool_def = loader.build_skill_tool_definition()
    print(f"工具名称: {tool_def['function']['name']}")
    print(f"参数: {tool_def['function']['parameters']}")
    
    # 测试 3: 获取单个 skill
    print("\n📋 测试 3: 获取单个 skill")
    print("-" * 40)
    
    test_names = ["发票", "融资", "不存在的skill"]
    for name in test_names:
        skill = loader.get_skill(name)
        if skill:
            print(f"✅ 找到 skill '{name}': {skill.description[:30]}...")
        else:
            print(f"❌ 未找到 skill '{name}'")
    
    # 测试 4: 重新加载
    print("\n📋 测试 4: 重新加载")
    print("-" * 40)
    
    reloaded = loader.reload()
    print(f"✅ 重新加载成功，共 {len(reloaded)} 个 skill")
    
    print("\n" + "=" * 60)
    print("✅ 所有测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
