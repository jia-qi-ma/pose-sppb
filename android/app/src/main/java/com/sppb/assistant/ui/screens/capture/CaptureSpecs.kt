package com.sppb.assistant.ui.screens.capture

import com.sppb.assistant.data.ITEM_BALANCE
import com.sppb.assistant.data.ITEM_STS
import com.sppb.assistant.data.ITEM_WALK

/**
 * 三类测试的拍摄说明文案。
 *
 * 来源：`docs/../使用说明.md` 的「拍摄要求」一节，逐条转成界面上的短句。
 * 文案原则：
 *  - 每条 ≤ 22 个汉字，能在一行半内读完；
 *  - 先说要做什么，再说为什么（治疗师/家属需要能解释和转述）；
 *  - 不出现任何量表名或判定性说法。
 *
 * 这是一个纯数据对象，改文案只改这里，不碰布局。
 */
data class CaptureSpec(
    val item: String,
    /** 卡片标题 */
    val title: String,
    /** 一句话目标 */
    val goal: String,
    /** 构图要点：每行一条，前置图标是序号 */
    val tips: List<String>,
    /** 机位要求（角度 / 距离 / 高度） */
    val camera: List<String>,
    /** 拍摄时长提示 */
    val durationHint: String,
    /** 需要分段时，每段的名字与秒数；不需要分段为空 */
    val phases: List<Phase> = emptyList(),
) {
    data class Phase(val label: String, val seconds: Int)

    /** 拍摄页顶部实时引导里显示的一句话摘要。 */
    val liveHint: String
        get() = when (item) {
            ITEM_STS -> "让受试者坐稳，双手抱在胸前，您退到 2.5–3 米外，全身和椅子一起入画。"
            ITEM_BALANCE -> "站到侧面偏 30 度的位置，蹲一点让脚拍清楚；每换一种站法说一声。"
            else -> "先把地面两条线的距离告诉我，人站在起点，起步后一路走完不要出画。"
        }
}

object CaptureSpecs {

    val STS = CaptureSpec(
        item = ITEM_STS,
        title = "5 次起坐",
        goal = "坐在椅子上，双手抱胸，尽快站起坐下 5 次。",
        tips = listOf(
            "正对受试者拍摄，不要斜着拍",
            "全身和椅子都要完整入画",
            "椅子不要带轮子，靠墙放稳",
            "双脚踩实地面，双手交叉抱在胸前",
            "起立要站直，坐下要坐到底",
        ),
        camera = listOf(
            "人与相机距离 2.5–3 米",
            "镜头与胸口差不多高，稍微偏低一点更稳",
            "手机竖着放，或者用支架固定住",
        ),
        durationHint = "一次约 15–30 秒，拍完按停止。",
    )

    val BALANCE = CaptureSpec(
        item = ITEM_BALANCE,
        title = "平衡三姿势",
        goal = "并排、半足距、全足距各站 10 秒。",
        tips = listOf(
            "从侧面偏 30 度拍，不能正对着拍",
            "脚必须拍清楚：画面里鞋长约一个拇指盖大",
            "三种站法依次做：并排 → 半足距 → 全足距",
            "每种站法保持 10 秒，换姿势时说一句「换」",
            "旁边有人护着，安全第一",
        ),
        camera = listOf(
            "相机放在受试者侧面偏前 30 度左右",
            "镜头压低，差不多拍到全身和脚底",
            "人与相机距离约 2–3 米，以脚看得清为准",
        ),
        durationHint = "整段约 40–60 秒，三种站法连着拍完再按停止。",
        phases = listOf(
            CaptureSpec.Phase("并排", 10),
            CaptureSpec.Phase("半足距", 10),
            CaptureSpec.Phase("全足距", 10),
        ),
    )

    val WALK = CaptureSpec(
        item = ITEM_WALK,
        title = "4 米步速",
        goal = "以平常速度走完 4 米，只走单程。",
        tips = listOf(
            "地面用胶带贴两条线，间距正好 4 米",
            "相机放在侧面，全程都能拍到人",
            "后置镜头画面从右往左走，前置镜像预览从左往右走",
            "走过终点再说一声「结束」，然后停下",
        ),
        camera = listOf(
            "手机竖放，保证画面能装下整条 4 米通道",
            "相机离通道约 3–4 米，尽量垂直",
            "拍摄前依次点起点和终点，核对线距",
            "导入视频应从右向左走，起终点按画面比例估算",
        ),
        durationHint = "一次约 5–10 秒，走过终点再按停止。",
    )

    fun of(item: String): CaptureSpec = when (item) {
        ITEM_STS -> STS
        ITEM_BALANCE -> BALANCE
        ITEM_WALK -> WALK
        else -> STS
    }
}
