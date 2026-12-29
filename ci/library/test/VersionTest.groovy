import static org.junit.jupiter.api.Assertions.assertEquals
import static org.junit.jupiter.api.Assertions.assertThrows

import lab.Version
import org.junit.jupiter.api.Test

class VersionTest {
    @Test
    void joinsBaseBuildAndCommit() {
        assertEquals('1.0.7-gabc1234', Version.of('1.0', '7', 'abc1234def5678'))
    }

    @Test
    void rejectsAnythingThatIsNotAVersion() {
        [['1', '7', 'abc1234'], ['1.0', 'x', 'abc1234'], ['1.0', '7', 'main'], ['1.0', '7', null]].each { arguments ->
            assertThrows(IllegalArgumentException) { Version.of(*arguments) }
        }
    }
}
