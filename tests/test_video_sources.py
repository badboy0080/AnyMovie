import unittest

from seedance import video_sources


class VideoSourcesTests(unittest.TestCase):
    def test_detect_bilibili(self):
        self.assertEqual(
            video_sources.detect_platform("https://www.bilibili.com/video/BV1xx411c7mD"),
            video_sources.PLATFORM_BILIBILI,
        )
        self.assertEqual(video_sources.detect_platform("https://b23.tv/abc123"), video_sources.PLATFORM_BILIBILI)

    def test_detect_douyin(self):
        self.assertEqual(
            video_sources.detect_platform("https://www.douyin.com/video/7123456789"),
            video_sources.PLATFORM_DOUYIN,
        )

    def test_detect_xiaohongshu(self):
        self.assertEqual(
            video_sources.detect_platform("https://www.xiaohongshu.com/explore/abc123"),
            video_sources.PLATFORM_XIAOHONGSHU,
        )
        self.assertEqual(video_sources.detect_platform("https://xhslink.com/abc"), video_sources.PLATFORM_XIAOHONGSHU)

    def test_detect_unknown(self):
        self.assertEqual(video_sources.detect_platform("https://example.com/video"), video_sources.PLATFORM_UNKNOWN)
        self.assertEqual(video_sources.detect_platform(""), video_sources.PLATFORM_UNKNOWN)

    def test_normalize_url(self):
        self.assertEqual(
            video_sources.normalize_url("www.bilibili.com/video/BV1"),
            "https://www.bilibili.com/video/BV1",
        )

    def test_build_script_from_analysis(self):
        text = video_sources.build_script_from_analysis(
            "## 分镜时间线\n\n| S1 | 0-5s | ... |",
            title="测试视频",
            platform="bilibili",
            source_url="https://bilibili.com/video/BV1",
        )
        self.assertIn("测试视频", text)
        self.assertIn("bilibili", text)
        self.assertIn("分镜时间线", text)
        self.assertIn("BV1", text)


if __name__ == "__main__":
    unittest.main()
