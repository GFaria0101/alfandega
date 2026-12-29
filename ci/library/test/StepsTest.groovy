import static org.junit.jupiter.api.Assertions.assertEquals
import static org.junit.jupiter.api.Assertions.assertFalse
import static org.junit.jupiter.api.Assertions.assertThrows
import static org.junit.jupiter.api.Assertions.assertTrue

import com.lesfurets.jenkins.unit.BasePipelineTest
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test

class StepsTest extends BasePipelineTest {
    List<String> environments = []

    @BeforeEach
    void prepare() {
        super.setUp()
        helper.registerAllowedMethod('withEnv', [List, Closure]) { List values, Closure body ->
            environments.addAll(values*.toString())
            body()
        }
        helper.registerAllowedMethod('withCredentials', [List, Closure]) { List ignored, Closure body -> body() }
        helper.registerAllowedMethod('usernamePassword', [Map]) { it }
        helper.registerAllowedMethod('string', [Map]) { it }
        helper.registerAllowedMethod('retry', [Integer, Closure]) { Integer times, Closure body -> body() }
        helper.registerAllowedMethod('error', [String]) { throw new IllegalStateException(it) }
        binding.setVariable('env', [:])
    }

    private step(String name) { loadScript("vars/${name}.groovy") }
    private List<String> shell() { helper.callStack.findAll { it.methodName == 'sh' }*.argsToString() }
    private int calls(String name) { helper.callStack.count { it.methodName == name } }

    @Test
    void gitopsPassesTheReleaseStepThroughTheEnvironment() {
        step('gitops').call('canary', '1.0.7-gabc1234', '25')
        assertTrue(environments.contains('RELEASE_STEP=canary 1.0.7-gabc1234 25'))
        // Neither the version nor the password may be written into the script itself.
        assertFalse(shell().any { it.contains('1.0.7') })
        assertTrue(shell().any { it.contains('$RELEASE_STEP') })
    }

    @Test
    void gitopsRefusesUnknownActions() {
        assertThrows(IllegalStateException) { step('gitops').call('delete-everything') }
        assertEquals(0, calls('sh'))
    }

    @Test
    void sonarqubeMarksTheBuildUnstableWhenItIsNotConfigured() {
        step('scan').sonarqube('1.0.7')
        assertEquals(1, calls('unstable'))
        assertEquals(0, calls('sh'))
    }

    @Test
    void checkmarxOneRunsOnlyWithALicence() {
        def scan = step('scan')
        scan.checkmarx()
        assertEquals(0, calls('sh'))
        binding.setVariable('env', [CX_BASE_URI: 'https://eu.ast.checkmarx.net'])
        step('scan').checkmarx()
        assertTrue(shell().any { it.contains('cx scan create') })
    }

    @Test
    void jfrogPromotionRunsOnlyWithJfrog() {
        step('publish').promote('1.0.7')
        assertEquals(0, calls('sh'))
        binding.setVariable('env', [JFROG_URL: 'https://example.jfrog.io/artifactory'])
        step('publish').promote('1.0.7')
        assertTrue(shell().any { it.contains('jfrog.py promote') })
    }

    @Test
    void logsInOnlyToJfrogAndNeverWritesTheToken() {
        step('publish').image('1.0.7')
        assertFalse(shell().any { it.contains('docker login') })
        binding.setVariable('env', [JFROG_URL: 'https://example.jfrog.io/artifactory'])
        step('publish').image('1.0.7')
        assertTrue(shell().any { it.contains('"$JFROG_TOKEN" | docker login') })
    }

    @Test
    void smokeAsksForTheCanaryOnlyWhenTold() {
        step('smoke').call(['flow'])
        assertTrue(environments.contains('EXTRA_HEADER='))
        environments.clear()
        step('smoke').call(['version', '1.0.7'], true)
        assertTrue(environments.containsAll(['EXTRA_HEADER=x-canary: always', 'E2E=version 1.0.7']))
    }
}
