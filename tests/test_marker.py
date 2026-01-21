"""
Skill Marker 模块测试脚本
测试标记的提取、附加和移除功能
"""
import sys
from pathlib import Path

# 设置编码
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.skill_marker import (
    extract_skill_marker, 
    append_skill_marker, 
    remove_skill_marker,
    has_skill_marker
)


def test_extract_skill_marker():
    """测试从 messages 中提取 Skill 标记"""
    print("\n" + "=" * 50)
    print("测试1: extract_skill_marker")
    print("=" * 50)
    
    # 测试用例 1: 有标记的消息
    messages1 = [
        {"role": "user", "content": "融资怎么操作？"},
        {"role": "assistant", "content": "融资操作流程如下...\n<!-- @skill:融资 -->"}
    ]
    result1 = extract_skill_marker(messages1)
    print(f"用例1 - 有标记: {result1}")
    assert result1 == "融资", f"期望 '融资'，实际 '{result1}'"
    
    # 测试用例 2: 没有标记的消息
    messages2 = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好！有什么可以帮你的？"}
    ]
    result2 = extract_skill_marker(messages2)
    print(f"用例2 - 无标记: {result2}")
    assert result2 is None, f"期望 None，实际 '{result2}'"
    
    # 测试用例 3: 多个 assistant 消息，取最后一个标记
    messages3 = [
        {"role": "assistant", "content": "第一次回复\n<!-- @skill:融资 -->"},
        {"role": "user", "content": "发票问题"},
        {"role": "assistant", "content": "发票处理...\n<!-- @skill:发票 -->"}
    ]
    result3 = extract_skill_marker(messages3)
    print(f"用例3 - 多个标记取最后: {result3}")
    assert result3 == "发票", f"期望 '发票'，实际 '{result3}'"
    
    print("✅ extract_skill_marker 测试通过")


def test_append_skill_marker():
    """测试附加 Skill 标记"""
    print("\n" + "=" * 50)
    print("测试2: append_skill_marker")
    print("=" * 50)
    
    # 测试用例 1: 普通内容附加标记
    content1 = "这是回复内容"
    result1 = append_skill_marker(content1, "融资")
    print(f"用例1 - 普通附加:")
    print(f"  输入: '{content1}'")
    print(f"  输出: '{result1}'")
    assert "<!-- @skill:融资 -->" in result1, "标记未附加"
    
    # 测试用例 2: 已有标记的内容，应该替换
    content2 = "回复内容\n<!-- @skill:旧标记 -->"
    result2 = append_skill_marker(content2, "新标记")
    print(f"用例2 - 替换标记:")
    print(f"  输入: '{content2}'")
    print(f"  输出: '{result2}'")
    assert "<!-- @skill:新标记 -->" in result2, "新标记未附加"
    assert "<!-- @skill:旧标记 -->" not in result2, "旧标记未移除"
    
    # 测试用例 3: 空内容
    result3 = append_skill_marker("", "测试")
    print(f"用例3 - 空内容: '{result3}'")
    assert "<!-- @skill:测试 -->" in result3, "空内容标记附加失败"
    
    print("✅ append_skill_marker 测试通过")


def test_remove_skill_marker():
    """测试移除 Skill 标记"""
    print("\n" + "=" * 50)
    print("测试3: remove_skill_marker")
    print("=" * 50)
    
    # 测试用例 1: 有标记的内容
    content1 = "回复内容\n<!-- @skill:融资 -->"
    result1 = remove_skill_marker(content1)
    print(f"用例1 - 移除标记:")
    print(f"  输入: '{content1}'")
    print(f"  输出: '{result1}'")
    assert "<!-- @skill:" not in result1, "标记未移除"
    
    # 测试用例 2: 没有标记的内容
    content2 = "普通回复内容"
    result2 = remove_skill_marker(content2)
    print(f"用例2 - 无标记内容: '{result2}'")
    assert result2 == content2 or result2.strip() == content2.strip(), "无标记内容被修改"
    
    print("✅ remove_skill_marker 测试通过")


def test_has_skill_marker():
    """测试检查是否有 Skill 标记"""
    print("\n" + "=" * 50)
    print("测试4: has_skill_marker")
    print("=" * 50)
    
    content1 = "回复内容\n<!-- @skill:融资 -->"
    content2 = "普通回复内容"
    
    result1 = has_skill_marker(content1)
    result2 = has_skill_marker(content2)
    
    print(f"用例1 - 有标记: {result1}")
    print(f"用例2 - 无标记: {result2}")
    
    assert result1 is True, "有标记应返回 True"
    assert result2 is False, "无标记应返回 False"
    
    print("✅ has_skill_marker 测试通过")


def test_integration():
    """集成测试：模拟多轮对话场景"""
    print("\n" + "=" * 50)
    print("集成测试: 模拟多轮对话")
    print("=" * 50)
    
    # 模拟第一轮：触发融资 Skill
    messages = [
        {"role": "user", "content": "融资怎么操作？"}
    ]
    
    # 假设 LLM 回复后，我们附加标记
    llm_response = "融资操作流程如下：1. 登录系统 2. 选择融资 3. 提交申请"
    marked_response = append_skill_marker(llm_response, "融资")
    messages.append({"role": "assistant", "content": marked_response})
    print(f"第一轮回复 (带标记): {marked_response[:50]}...")
    
    # 模拟第二轮：用户追问
    messages.append({"role": "user", "content": "手续费多少？"})
    
    # 检测标记，预加载
    preloaded_skill = extract_skill_marker(messages)
    print(f"第二轮提取到预加载 Skill: {preloaded_skill}")
    assert preloaded_skill == "融资", "应该提取到融资 Skill"
    
    # 模拟第二轮回复
    llm_response2 = "融资手续费为 0.5%"
    marked_response2 = append_skill_marker(llm_response2, preloaded_skill)
    messages.append({"role": "assistant", "content": marked_response2})
    print(f"第二轮回复 (带标记): {marked_response2}")
    
    # 模拟第三轮：切换话题
    messages.append({"role": "user", "content": "发票问题怎么处理？"})
    preloaded_skill2 = extract_skill_marker(messages)
    print(f"第三轮预加载 Skill (仍是融资): {preloaded_skill2}")
    
    # 假设 LLM 调用了新的 Skill
    new_skill = "发票"
    llm_response3 = "发票处理流程是..."
    marked_response3 = append_skill_marker(llm_response3, new_skill)
    messages.append({"role": "assistant", "content": marked_response3})
    print(f"第三轮回复 (新 Skill 标记): {marked_response3}")
    
    # 验证最后的标记
    final_skill = extract_skill_marker(messages)
    print(f"最终标记: {final_skill}")
    assert final_skill == "发票", "应该是发票"
    
    print("✅ 集成测试通过")


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("🧪 Skill Marker 模块测试")
    print("=" * 60)
    
    try:
        test_extract_skill_marker()
        test_append_skill_marker()
        test_remove_skill_marker()
        test_has_skill_marker()
        test_integration()
        
        print("\n" + "=" * 60)
        print("🎉 所有测试通过！")
        print("=" * 60)
    except AssertionError as e:
        print(f"\n❌ 测试失败: {e}")
    except Exception as e:
        print(f"\n❌ 测试异常: {e}")
        import traceback
        traceback.print_exc()
