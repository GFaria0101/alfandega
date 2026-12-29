package lab

/** The version of a build: the same for the image, the chart and the Datadog "version" tag. */
class Version implements Serializable {
    private static final long serialVersionUID = 1L

    static String of(String base, String build, String commit) {
        if (!(base ==~ /\d+\.\d+/)) {
            throw new IllegalArgumentException("base version must look like 1.0, not '${base}'")
        }
        if (!(build ==~ /\d+/)) {
            throw new IllegalArgumentException("build number must be a number, not '${build}'")
        }
        if (!(commit ==~ /[0-9a-f]{7,40}/)) {
            throw new IllegalArgumentException("not a commit: '${commit}'")
        }
        // The "g" keeps the suffix valid SemVer when the commit starts with 0 and has only digits.
        return "${base}.${build}-g${commit.take(7)}".toString()
    }
}
