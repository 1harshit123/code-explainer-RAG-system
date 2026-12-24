import axios from 'axios';
import { useState } from 'react';
import { useGoogleLogin } from '@react-oauth/google';

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

const InputField = ({ type, placeholder, value, onChange }) => (
    <div className="relative group w-full">
        <div className="absolute -inset-0.5 bg-gradient-to-r from-neutral-800 to-neutral-700 rounded-xl blur opacity-30 group-focus-within:opacity-60 transition duration-300" />
        <div className="relative flex items-center bg-neutral-900 border border-neutral-800 rounded-xl shadow-2xl shadow-black/80">
            <input
                type={type}
                value={value}
                onChange={onChange}
                placeholder={placeholder}
                required
                className="w-full bg-transparent px-4 py-3 text-sm text-neutral-200 placeholder-neutral-500 focus:outline-none"
            />
        </div>
    </div>
);

export default function AuthPage({ onLoginSuccess }) {
    const [isLogin, setIsLogin] = useState(true);

    const [emailOrUsername, setEmailOrUsername] = useState("");
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [confirmPassword, setConfirmPassword] = useState("");

    const [error, setError] = useState(null);
    const [loading, setLoading] = useState(false);

    const logging = () => {
        console.log(emailOrUsername)
        console.log(email)
        console.log(password)
        console.log(confirmPassword)
    }

    const toggleView = () => {
        setIsLogin(!isLogin);
        setError(null);
        setPassword("");
        setConfirmPassword("");
    };

    const stateRefresher = () => {
        setIsLogin(true)
        setEmailOrUsername("")
        setEmail("")
        setPassword("")
        setConfirmPassword("")
    }
    const handleOauth = useGoogleLogin({
        onSuccess: async (tokenResponse) => {
            console.log("Token response", tokenResponse)
            setLoading(true);
            setError(null);

            try {
                const googleAccessToken = tokenResponse.access_token;
                console.log("Google access token", googleAccessToken)
                const response = await fetch(`${API_URL}/api/auth/google`, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({ token: googleAccessToken }),
                });

                if (!response.ok) {
                    const errorData = await response.js
                // Send this token to your FastAPI backendon();
                    throw new Error(errorData.detail || 'Backend authentication failed');
                }

                const data = await response.json();
                console.log("access_token =", data.access_token);
                console.log("user =", data.user);

                localStorage.setItem('token', data.access_token);
                localStorage.setItem('user', JSON.stringify(data.user));

                console.log("Stored token:", localStorage.getItem("token"));
                console.log("Stored user:", localStorage.getItem("user"));

                window.location.href = '/';

            } catch (err) {
                console.error('Google Auth Error:', err);
                setError(err.message || 'Failed to authenticate with the server.');
            } finally {
                setLoading(false);
            }
        },
        onError: (errorResponse) => {
            console.error('Google Login Failed:', errorResponse);
            setError('Google Sign-In was closed or failed to initialize.');
        },
    });

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError(null);
        setLoading(true);

        try {
            if (isLogin) {
                const response = await axios.post(`${API_URL}/api/auth/login`, {
                    emailOrUsername: emailOrUsername, 
                    password: password,
                });
                localStorage.setItem("token", response.data.access_token);
                stateRefresher();
                onLoginSuccess();
            } else {
                if (password !== confirmPassword) {

                    setError("Passwords do not match.");
                    setLoading(false);
                    return;
                }

                const response = await axios.post(`${API_URL}/api/auth/register`, {
                    emailOrUsername: emailOrUsername,
                    email: email,
                    password: password,
                    confirmPassword: confirmPassword
                });
                localStorage.setItem("token", response.data.access_token);
                stateRefresher();
                onLoginSuccess();
            }
        } catch (err) {
            const detail = err.response?.data?.detail || "System rejected the request. Please verify credentials.";
            setError(detail);
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="relative w-full max-w-sm bg-neutral-900 border border-neutral-800 rounded-2xl p-8 shadow-2xl">

            <div className="text-center mb-6">
                <h2 className="text-2xl font-bold tracking-tight text-white">
                    {isLogin ? 'Access Workspace' : 'Initialize Account'}
                </h2>
                <p className="text-xs font-mono text-neutral-400 mt-2">
                    codeRAG Core Engine v1.0
                </p>
            </div>

            {/* Error Message Display UI */}
            {error && (
                <div className="mb-4 px-3 py-2 bg-red-500/10 border border-red-500/20 rounded-lg flex items-center space-x-2 text-red-400 text-xs">
                    <svg className="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    <span>{error}</span>
                </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
                {isLogin ? (
                    <>
                        <InputField
                            type="text"
                            placeholder="Username or email"
                            value={emailOrUsername}
                            onChange={(e) => setEmailOrUsername(e.target.value)}
                        />
                        <InputField
                            type="password"
                            placeholder="Password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                        />
                    </>
                ) : (
                    <>
                        <InputField
                            type="text"
                            placeholder="Username"
                            value={emailOrUsername}
                            onChange={(e) => setEmailOrUsername(e.target.value)}
                        />
                        <InputField
                            type="email"
                            placeholder="Email"
                            value={email}
                            onChange={(e) => setEmail(e.target.value)}
                        />
                        <InputField
                            type="password"
                            placeholder="Password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                        />
                        <InputField
                            type="password"
                            placeholder="Confirm Password"
                            value={confirmPassword}
                            onChange={(e) => setConfirmPassword(e.target.value)}
                        />
                    </>
                )}

                <button
                    type="submit"
                    disabled={loading}
                    onClick={logging}
                    className="w-full bg-white text-neutral-950 font-medium text-xs tracking-wide uppercase px-6 py-3.5 rounded-xl hover:bg-neutral-200 active:scale-95 disabled:opacity-50 disabled:pointer-events-none transition-all duration-150 mt-2 flex items-center justify-center"
                >
                    {loading ? (
                        <div className="h-4 w-4 border-2 border-neutral-950 border-t-transparent rounded-full animate-spin" />
                    ) : (
                        isLogin ? 'Sign In' : 'Create Account'

                    )}
                </button>
            </form>

            {isLogin && (
                <>
                    <div className="flex items-center space-x-4 my-6">
                        <div className="flex-1 border-t border-neutral-800"></div>
                        <span className="text-xs font-mono text-neutral-500 uppercase tracking-widest">or</span>
                        <div className="flex-1 border-t border-neutral-800"></div>
                    </div>

                    <button
                        type="button"
                        className="w-full flex items-center justify-center space-x-3 bg-neutral-900 border border-neutral-800 text-neutral-300 font-medium text-xs tracking-wide uppercase px-6 py-3.5 rounded-xl hover:bg-neutral-800 active:scale-95 transition-all duration-150"
                        onClick={handleOauth}
                    >
                        <svg className="h-4 w-4" viewBox="0 0 24 24">
                            <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4" />
                            <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853" />
                            <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05" />
                            <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335" />
                        </svg>
                        <span>Sign in via Google</span>
                    </button>
                </>
            )}

            <div className="mt-8 text-center">
                <button
                    onClick={toggleView}
                    className="text-xs font-mono text-emerald-500/80 hover:text-emerald-400 transition-colors focus:outline-none"
                >
                    {isLogin ? "Didn't have an account? Sign up" : "Already have an account? Sign in"}
                </button>
            </div>
        </div>
    );
}